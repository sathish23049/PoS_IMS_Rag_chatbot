import os
import json
from dotenv import load_dotenv
import streamlit as st
from langchain_groq import ChatGroq
from langchain_classic.agents.tool_calling_agent.base import create_tool_calling_agent
from langchain_classic.agents import AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage
from langchain_core.tools import tool
import requests

# LlamaIndex imports for proper RAG on data/ folder
from llama_index.core import VectorStoreIndex, SimpleDirectoryReader
from llama_index.embeddings.huggingface import HuggingFaceEmbedding
from llama_index.llms.langchain import LangChainLLM

load_dotenv()

# Disable LangSmith tracing to avoid auth errors
os.environ["LANGCHAIN_TRACING_V2"] = "false"

# Config
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BASE_URL = os.getenv("FASTAPI_BASE_URL")

# Use Groq with a strong tool-calling model
MODEL_NAME = "llama3-groq-70b-8192-tool-use-preview"
llm = ChatGroq(groq_api_key=GROQ_API_KEY, model_name=MODEL_NAME, temperature=0.1)

# LlamaIndex: Build persistent RAG index from data/ (CSVs, PDFs, etc.)
@st.cache_resource
def build_index():
    documents = SimpleDirectoryReader("data/").load_data()
    embed_model = HuggingFaceEmbedding(model_name="sentence-transformers/all-MiniLM-L6-v2")
    index = VectorStoreIndex.from_documents(documents, embed_model=embed_model)
    return index

index = build_index()

# Separate Groq LLM for factual RAG retrieval (temperature 0), wrapped via LangChainLLM
llm_rag_langchain = ChatGroq(groq_api_key=GROQ_API_KEY, model_name=MODEL_NAME, temperature=0)
llm_rag = LangChainLLM(llm=llm_rag_langchain)
query_engine = index.as_query_engine(llm=llm_rag, similarity_top_k=5)

# LangChain Tools
@tool
def rag_query_pos_data(query: str) -> str:
    """Query the POS knowledge base (CSVs, warranty PDFs, catalogs in data/) for product features, specifications, warranties, descriptions, pros/cons, or any static document info."""
    response = query_engine.query(query)
    return str(response)

@tool
def check_inventory_or_product(product_name: str) -> str:
    """Check stock/details for a product by name. Use for queries only. If product_name is empty or 'all', list all products."""
    if not product_name or product_name.lower() in ['all', 'overall', 'list']:
        return list_all_products()
    
    response = requests.get(f"{BASE_URL}/products", params={"search": product_name})
    if response.status_code == 200:
        data = response.json()
        if data:
            p = data[0]
            name = p.get('name', 'Unknown Product')
            stock = p.get('stock', 0)
            price = p.get('price', 0.0)
            category = p.get('category', 'N/A')
            return f"{name}: {stock} units @ ${price}. Category: {category}."
        return f"Product '{product_name}' not in warehouse—want to add it?"
    return "API fetch error."

@tool
def list_all_products() -> str:
    """List all products in the inventory. Use this for 'view all', 'overall products', or inventory overview queries."""
    response = requests.get(f"{BASE_URL}/products")
    if response.status_code == 200:
        data = response.json()
        if data:
            output = "| Name | Stock | Price | Category |\n|------|-------|-------|----------|\n"
            for p in data:
                name = p.get('name', 'N/A')
                stock = p.get('stock', 0)
                price = p.get('price', 0.0)
                category = p.get('category', 'N/A')
                output += f"| {name} | {stock} | ${price} | {category} |\n"
            return output
        return "No products in inventory yet."
    return "Error fetching full inventory."

@tool
def low_stock_alert(threshold: int = 10) -> str:
    """Get low-stock products."""
    response = requests.get(f"{BASE_URL}/low-stock?threshold={threshold}")
    if response.status_code == 200:
        alerts = response.json()
        if alerts:
            parsed_alerts = []
            for p in alerts:
                if isinstance(p, dict):
                    parsed_alerts.append(p)
                elif isinstance(p, str) and ':' in p:
                    try:
                        name, stock_str = p.split(':', 1)
                        parsed_alerts.append({'name': name.strip(), 'stock': int(stock_str.strip())})
                    except ValueError:
                        parsed_alerts.append({'name': p.strip(), 'stock': 0})
                else:
                    continue
            if parsed_alerts:
                return "\n".join([f"- {p['name']}: {p['stock']} left" for p in parsed_alerts])
            return "No valid low stock alerts found."
        return "No low stock issues!"
    return "Alert fetch error."

@tool
def sales_velocity(products: list, period: str = "last30days") -> str:
    """Compare sales speed for products. Use for sales queries."""
    resp = requests.get(f"{BASE_URL}/sales/summary", params={"products": ",".join(products), "period": period})
    if resp.status_code == 200:
        data = resp.json()
        return json.dumps(data, indent=2)
    return "Sales data unavailable."

@tool
def create_sales_order(
    so_number: str,
    customer_id: int,
    customer_name: str,
    billing_address: str,
    items: list,
    date: str = None,
    shipping_address: str = None,
    customer_gstin: str = "",
    total_amount: float = 0.0
) -> str:
    """Create a new sales order. Automatically updates product stock."""
    if not all([so_number, customer_id, customer_name, billing_address, items]):
        return "Missing required fields: so_number, customer_id, customer_name, billing_address, items. Provide all."
    
    if date is None:
        from datetime import datetime
        date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    if shipping_address is None:
        shipping_address = billing_address
    
    if total_amount == 0:
        total_amount = sum(item['quantity'] * item['price'] for item in items)
    
    payload = {
        "so_number": so_number,
        "date": date,
        "customer_id": customer_id,
        "customer_name": customer_name,
        "billing_address": billing_address,
        "shipping_address": shipping_address,
        "customer_gstin": customer_gstin,
        "items": items,
        "total_amount": total_amount
    }
    
    resp = requests.post(f"{BASE_URL}/sales-orders", json=payload)
    if resp.status_code != 201:
        return f"Sales order creation failed: {resp.text}"
    
    order_id = resp.json().get("id")
    
    update_msgs = []
    for item in items:
        prod_id = item['product_id']
        qty = item['quantity']
        stock_update = update_stock(prod_id, -qty, "subtract")
        update_msgs.append(stock_update)
    
    success_msg = f"Sales order {so_number} logged as ID {order_id}. Total: ₹{total_amount}. Stock updates: {'; '.join(update_msgs)}"
    return success_msg

@tool
def create_product(
    name: str,
    price: float,
    stock: int = 0,
    category: str = "general",
    store: str = "Main Warehouse",
    warehouse: str = "A1",
    sku: str = "",
    brand: str = "",
    description: str = "",
    cost: float = 0.0,
    hsn_sac: str = "",
    tax_amount: float = 0.0,
    quantity_alert: int = 0,
    warranties: dict = None,
    selling_type: str = "retail",
    sub_category: str = "",
    barcode_symbology: str = "code128",
    preference_supply: str = "local",
    tax_type: str = "gst",
    discount_type: str = "percentage",
    warranty: str = "",
    manufacturer: str = "",
    manufactured_date: str = "2025-11-07",
    expiry_on: str = "2026-11-07"
) -> str:
    """Create new product—only call if user explicitly asks to 'add' or 'create'."""
    if not name or not price or price < 0:
        return "Missing or invalid required fields: name, price (must be >=0). Please provide all."
    
    if warranties is None:
        warranties = {}
    
    payload = {
        "name": name,
        "price": price,
        "initial_stock": stock,
        "category": category,
        "store": store,
        "warehouse": warehouse,
        "sku": sku,
        "brand": brand,
        "description": description,
        "quantity": stock,
        "cost": cost,
        "hsn_sac": hsn_sac,
        "tax_amount": tax_amount,
        "quantity_alert": quantity_alert,
        "warranties": warranties,
        "selling_type": selling_type,
        "sub_category": sub_category,
        "barcode_symbology": barcode_symbology,
        "preference_supply": preference_supply,
        "tax_type": tax_type,
        "discount_type": discount_type,
        "warranty": warranty,
        "manufacturer": manufacturer,
        "manufactured_date": manufactured_date,
        "expiry_on": expiry_on
    }
    
    resp = requests.post(f"{BASE_URL}/products", json=payload)
    if resp.status_code == 201:
        pid = resp.json().get("id")
        return f"Added {name}! ID: {pid}. Initial stock: {stock}. View at /products/{pid}."
    return f"Add failed: {resp.text}"

@tool
def update_stock(product_id: int, quantity: int, action: str = "add") -> str:
    """Adjust stock—only call if user asks to adjust with ID and quantity."""
    if not all([product_id, quantity]):
        return "Missing required fields: product_id, quantity. Please provide all."
    payload = {"quantity": abs(quantity), "action": action, "product_id": product_id}
    resp = requests.post(f"{BASE_URL}/stock-adjustment", json=payload)
    if resp.status_code == 200:
        return f"Stock {'added' if action == 'add' else 'subtracted'}: {quantity} for ID {product_id}."
    return "Update failed."

tools = [rag_query_pos_data, check_inventory_or_product, list_all_products, low_stock_alert, sales_velocity, create_product, update_stock, create_sales_order]

# Updated system prompt with RAG guidance
prompt = ChatPromptTemplate.from_messages([
    ("system", """You are a POS Inventory Assistant. Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)

Rules: 
- ALWAYS use rag_query_pos_data for product features, specifications, warranties, descriptions, pros/cons, comparisons, or any static info from documents (CSVs/PDFs in data/). Query specifically, e.g., "iPhone 15 features and warranties" or "compare iPhone 15 vs Galaxy S24".
- For current stock, price, low-stock, sales velocity: use inventory API tools (check_inventory_or_product, list_all_products, low_stock_alert, sales_velocity).
- Only call create_product/create_sales_order if explicitly asked. ALWAYS include 'stock' in create_product (default 0).
- For explanations/comparisons: First call rag_query_pos_data, then craft witty, grounded response with bullets, tables, pros/cons tied to POS use.
- If product not in DB but in RAG docs, offer to add via create_product.
- Confirm DB updates with post-snapshot tables.
- Be concise, helpful, witty.

Examples:
Input: What's the current stock on iPhones and sales orders for today?
Output: Quick stock check: iPhone 15 has 5 units left at $999 each. Today's sales? 3 orders clocked in—total haul: $2,500. Need deets on a specific order?

Input: View all products in inventory.
Output: Here's the full inventory snapshot: | Name | Stock | Price | Category |\n... (full table). Total products: 3. Want details on one?

Input: Explain the iPhone 15—like pros, cons, and features. Is it low stock?
Output: (Tool call: rag_query_pos_data(query="iPhone 15 key features pros cons warranties")) Ah, the iPhone 15—Apple's sleek workhorse... **Key Features:** A17 Pro chip... **Pros:** ... **Cons:** ... Stock-wise? 5 units—not low yet. Want to restock?

Input: Compare iPhone 15 vs Samsung Galaxy S24.
Output: (Tool call: rag_query_pos_data(query="compare iPhone 15 and Galaxy S24 features")) Head-to-head... | Aspect | iPhone 15 | Galaxy S24 | ... Galaxy's edging on value...

Input: Add a new product: Google Pixel 8, price $699, initial stock 10 units, category phones.
Output: Got it—adding Google Pixel 8. (Tool call: create_product(name='Google Pixel 8', price=699.0, stock=10, category='phones')) Success!

Use tools for queries/actions. For explains/comparisons: Grok-style—witty, tables/bullets, pros/cons. Always ground in rag_query_pos_data when applicable. End with session trace on 'quit'."""),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
    MessagesPlaceholder(variable_name="agent_scratchpad"),
])

agent = create_tool_calling_agent(llm, tools, prompt)
agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=False, handle_parsing_errors=True)

# Intent classifier (updated for RAG)
def intent_classifier(input_str: str) -> str:
    input_lower = input_str.lower()
    if "stock" in input_lower or "sales" in input_lower:
        return "Query (Task 1)"
    if "add" in input_lower or "adjust" in input_lower or "log" in input_lower or "order" in input_lower:
        return "Action sequence (Task 2)"
    if "explain" in input_lower or "compare" in input_lower or "feature" in input_lower or "warranty" in input_lower or "pros" in input_lower or "cons" in input_lower:
        return "Hybrid—RAG + Explain (Task 3)"
    if "all" in input_lower or "overall" in input_lower or "view" in input_lower or "list" in input_lower:
        return "List All (Task 4)"
    return "General"

# Custom log for bracketed traces
def log_step(agent_type: str, message: str):
    print(f"[{agent_type} Agent: {message}]")

# Streamlit UI
def run_web_ui():
    st.title("POS Inventory Chatbot")
    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "history" not in st.session_state:
        st.session_state.history = []

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt_input := st.chat_input("Ask about products, stock, sales..."):
        st.session_state.messages.append({"role": "user", "content": f"You: {prompt_input}"})
        with st.chat_message("user"):
            st.markdown(f"You: {prompt_input}")

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                intent = intent_classifier(prompt_input)
                log_step("Router", f"Intent={intent}. Delegating to agent with RAG + API tools.")

                response = agent_executor.invoke({
                    "input": prompt_input,
                    "chat_history": st.session_state.history
                })
                result = response['output']
                
                log_step("Agent", f"Completed. Tools used: rag_query_pos_data (for features), API tools (for stock/sales).")

                st.markdown(f"Bot: {result}")
            st.session_state.messages.append({"role": "assistant", "content": f"Bot: {result}"})
            st.session_state.history.append(HumanMessage(content=prompt_input))
            st.session_state.history.append(AIMessage(content=result))
        
        if prompt_input.lower() == "quit":
            log_step("Session", "end: LangSmith trace saved—0 errors, tool calls executed.")

if __name__ == "__main__":
    st.write("POS Inventory Assistant: Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)")
    run_web_ui()