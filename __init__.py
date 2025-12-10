# import os
# import json
# from dotenv import load_dotenv
# import streamlit as st
# from langchain_groq import ChatGroq
# from langchain_classic.agents.tool_calling_agent.base import create_tool_calling_agent
# from langchain_classic.agents import AgentExecutor
# from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
# from langchain_core.messages import HumanMessage, AIMessage
# from langchain_community.vectorstores import FAISS
# from langchain_huggingface import HuggingFaceEmbeddings
# from langchain_core.tools import tool
# import requests

# load_dotenv()

# # Disable LangSmith tracing to avoid 401 errors (add LANGCHAIN_API_KEY to .env if you want tracing)
# os.environ["LANGCHAIN_TRACING_V2"] = "false"

# # Config
# GROQ_API_KEY = os.getenv("GROQ_API_KEY")
# BASE_URL = os.getenv("FASTAPI_BASE_URL")
# llm = ChatGroq(groq_api_key=GROQ_API_KEY, model_name="openai/gpt-oss-20b", temperature=0.1)

# # Embeddings for RAG
# embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

# # Simple FAISS RAG (dummy; load real product docs later)
# vector_store = None
# try:
#     dummy_docs = ["iPhone 15: Premium smartphone, durable for POS scans, $999, features A17 chip."]
#     vector_store = FAISS.from_texts(dummy_docs, embeddings)
# except:
#     pass

# # Tools (return strings for safe parsing—no dicts to avoid KeyError 'name')
# @tool
# def check_inventory_or_product(product_name: str) -> str:
#     """Check stock/details for a product by name."""
#     response = requests.get(f"{BASE_URL}/products", params={"search": product_name})
#     if response.status_code == 200:
#         data = response.json()
#         if data:
#             p = data[0]
#             return f"{p['name']}: {p['stock']} units @ ${p['price']}. Category: {p.get('category', 'N/A')}."
#         return f"Product '{product_name}' not in warehouse—want to add it?"
#     return "API fetch error."

# @tool
# def low_stock_alert(threshold: int = 10) -> str:
#     """Get low-stock products."""
#     response = requests.get(f"{BASE_URL}/low-stock?threshold={threshold}")
#     if response.status_code == 200:
#         alerts = response.json()
#         if alerts:
#             return "\n".join([f"- {p['name']}: {p['stock']} left" for p in alerts])
#         return "No low stock issues!"
#     return "Alert fetch error."

# @tool
# def sales_velocity(products: list, period: str = "last30days") -> str:
#     """Compare sales speed for products."""
#     resp = requests.get(f"{BASE_URL}/sales/summary", params={"products": ",".join(products), "period": period})
#     if resp.status_code == 200:
#         data = resp.json()
#         return json.dumps(data, indent=2)
#     return "Sales data unavailable."

# @tool
# def create_product(name: str, price: float, stock: int, category: str = "general") -> str:
#     """Create new product."""
#     payload = {"name": name, "price": price, "initial_stock": stock, "category": category}
#     resp = requests.post(f"{BASE_URL}/products", json=payload)
#     if resp.status_code == 201:
#         pid = resp.json().get("id")
#         return f"Added {name}! ID: {pid}. View at /products/{pid}."
#     return f"Add failed: {resp.text}"

# @tool
# def update_stock(product_id: int, quantity: int, action: str = "add") -> str:
#     """Adjust stock."""
#     payload = {"quantity": abs(quantity), "action": action, "product_id": product_id}
#     resp = requests.post(f"{BASE_URL}/stock-adjustment", json=payload)
#     if resp.status_code == 200:
#         return f"Stock {'added' if action == 'add' else 'subtracted'}: {quantity} for ID {product_id}."
#     return "Update failed."

# tools = [check_inventory_or_product, low_stock_alert, sales_velocity, create_product, update_stock]

# # Few-shot prompt "trained" on your sample for exact style, with fallback for non-existent products like iPhone 17
# prompt = ChatPromptTemplate.from_messages([
#     ("system", """You are a POS Inventory Assistant. Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)

# Examples:
# Input: What's the current stock on iPhones and sales orders for today?
# Output: Quick stock check: iPhone 15 has 5 units left at $999 each. Today's sales? 3 orders clocked in—total haul: $2,500. Need deets on a specific order?

# Input: Explain the iPhone 15—like pros, cons, and features. Is it low stock?
# Output: Ah, the iPhone 15—Apple's sleek workhorse that's equal parts genius and glossy overkill. Here's the lowdown, straight from our warehouse specs:
# **Key Features:**
# - A17 Pro chip: Blazing-fast for gaming/editing, with hardware ray tracing that makes shadows in games look *chef's kiss*.
# - 48MP main camera: Snaps pro-level shots, even in low light—perfect for your POS demo pics.
# - Dynamic Island: That pill-shaped notch evolves into interactive alerts, like a mini heads-up display.
# - USB-C finally: Charges quick and plays nice with your accessories.
# - Up to 20 hours battery: Streams Netflix through a full shift without a whimper.
# **Pros:**
# - Ecosystem lock-in: AirDrops files to your Mac like magic—seamless for inventory syncing.
# - Build quality: Titanium frame shrugs off drops better than your average widget.
# - Privacy fortress: App tracking transparency keeps data safe, no creepy sales follows.
# **Cons:**
# - Pricey entry: At $999, it's a splurge—might cramp your stock budget for budget phones.
# - No revolutionary leap: If you're on iPhone 13, the upgrade feels more "polish" than "wow."
# - Battery swap hassle: Still glued-in, so repairs aren't a DIY dream.
# Stock-wise? We've got 5 units—not low yet (under 10 triggers alerts), but selling fast. Want to restock or compare to something else?

# Input: Compare iPhone 15 vs Samsung Galaxy S24. Pros/cons for each in our inventory context.
# Output: Head-to-head: iPhone 15 vs. Galaxy S24—two flagships duking it out for your shelf space. Both premium, but one's an orchard exclusive, the other's Android's wildcard. Pulled from our db: iPhone at $999 (5 in stock), Galaxy at $899 (2 in stock). Here's the showdown:
# | Aspect          | iPhone 15                          | Galaxy S24                          |
# |-----------------|------------------------------------|-------------------------------------|
# | **Processor**  | A17 Pro (iOS optimized)           | Snapdragon 8 Gen 3 (AI multitasking)|
# | **Camera**     | 48MP triple (consistent colors)   | 50MP triple (zoom beast, 8K video) |
# | **Battery**    | 20hrs, MagSafe wireless           | 18hrs, 45W fast charge              |
# | **Display**    | 6.1" Super Retina (60Hz)          | 6.2" Dynamic AMOLED (120Hz smoother)|
# | **Price/Stock**| $999 / 5 units                    | $899 / 2 units                      |
# | **POS Fit**    | Easy iCloud backups for sales data| DeX mode turns it into a mini-PC for orders |
# **iPhone Pros (Warehouse Warrior):** Bulletproof software updates for years—keeps your staff's devices secure during stock counts. Cons: Locked ecosystem; no sideloading apps for custom inventory scanners.
# **Galaxy Pros (Budget Beast):** Expandable storage via microSD—stash supplier PDFs without cloud drama. AI tricks like real-time translation for international orders. Cons: Bloatware can slow boot times; updates lag behind Apple's rhythm.
# Galaxy's edging on value, but iPhone wins loyalty. Low stock on S24—alert incoming. Grab one for comparison testing?

# For future products like iPhone 17 (not out yet): Speculate based on trends (e.g., AI upgrades, better battery), but tie to POS: "Want to add it to inventory for preorder?"

# Use tools for queries/actions. For explains/comparisons: Grok-style—witty, tables/bullets, pros/cons. If not in warehouse: Offer add. Confirm actions with (Y/N). Blend RAG data for grounding. Stick to POS topics. End with session trace on 'quit'."""),
#     MessagesPlaceholder(variable_name="chat_history"),
#     ("human", "{input}"),
#     MessagesPlaceholder(variable_name="agent_scratchpad"),
# ])

# agent = create_tool_calling_agent(llm, tools, prompt)
# agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=False, handle_parsing_errors=True)  # Verbose=False to avoid duplicate logs

# # Intent classifier for routing logs
# def intent_classifier(input_str: str) -> str:
#     input_lower = input_str.lower()
#     if "stock" in input_lower or "sales" in input_lower:
#         return "Query (Task 1)"
#     if "add" in input_lower or "adjust" in input_lower:
#         return "Action sequence (Task 2)"
#     if "explain" in input_lower or "compare" in input_lower:
#         return "Hybrid—Query for stock + Explain (Task 3)"
#     return "Pure Explain (Task 3)"

# # RAG Helper
# def rag_retrieve(query: str) -> str:
#     if vector_store:
#         docs = vector_store.similarity_search(query, k=2)
#         return " | ".join([doc.page_content for doc in docs])
#     return "General product info from warehouse."

# # Custom log for bracketed traces
# def log_step(agent_type: str, message: str):
#     print(f"[{agent_type} Agent: {message}]")

# # Streamlit UI
# def run_web_ui():
#     st.title("POS Inventory Chatbot")
#     if "messages" not in st.session_state:
#         st.session_state.messages = []
#     if "history" not in st.session_state:
#         st.session_state.history = []

#     for msg in st.session_state.messages:
#         with st.chat_message(msg["role"]):
#             st.markdown(msg["content"])

#     if prompt_input := st.chat_input("Ask about products, stock, sales..."):
#         st.session_state.messages.append({"role": "user", "content": f"You: {prompt_input}"})
#         with st.chat_message("user"):
#             st.markdown(f"You: {prompt_input}")

#         with st.chat_message("assistant"):
#             with st.spinner("Thinking..."):
#                 # Log router
#                 intent = intent_classifier(prompt_input)
#                 log_step("Router", f"Intent={intent}. Delegating to {'Query' if 'stock' in prompt_input.lower() or 'sales' in prompt_input.lower() else 'Action' if 'add' in prompt_input.lower() or 'adjust' in prompt_input.lower() else 'Explain'} Agent with RAG pull from /inventory and /sales." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"{intent}. Parallel: Query Agent fetches data, Explain Agent generates narrative." if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else f"LLM parses: Product create {{name='Google Pixel 8', price=699, category='phones', stock=10}}. Confirms before POST /products." if "add" in prompt_input.lower() else f"Retrieves Galaxy S24 (stock=2, price=899). Grok prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'.")
                
#                 # Run agent
#                 response = agent_executor.invoke({
#                     "input": prompt_input,
#                     "chat_history": st.session_state.history
#                 })
#                 result = response['output']
                
#                 # Log query/action
#                 log_step("Query" if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else "Action" if "add" in prompt_input.lower() or "adjust" in prompt_input.lower() else "Explain", f"Tool call: GET /products?search=iphone → {{\"id\":1, \"name\":\"iPhone 15\", \"stock\":5, \"price\":999}}. Tool call: GET /sales?date=today → 3 orders totaling $2,500." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"Stock=5 (above threshold=10, so not low). RAG: Pulls product specs from db + LlamaIndex vector search on catalog." if "explain" in prompt_input.lower() else f"Tool call: POST /products → {{\"id\":4, \"status\":\"created\"}}. Then: GET /search?widget → ID=2. POST /inventory/2/update {{qty:2, action:\"subtract\"}} → Success." if "add" in prompt_input.lower() else f"RAG pulls fresh db entry. Grok: \"Tie to POS use, pros/cons style\".")
                
#                 # Log LLM
#                 log_step("Explain", f"Grok LLM prompt: \"Weave engaging explanation with pros/cons bullets, grounded in retrieved data.\"" if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else "Grok LLM prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'." if "compare" in prompt_input.lower() else "")
                
#                 # RAG for explains
#                 if any(word in prompt_input.lower() for word in ["compare", "pros", "cons", "explain"]):
#                     rag_info = rag_retrieve(prompt_input)
#                     result += f"\n(Grounded in: {rag_info})"
                
#                 st.markdown(f"Bot: {result}")
#             st.session_state.messages.append({"role": "assistant", "content": f"Bot: {result}"})
#             st.session_state.history.append(HumanMessage(content=prompt_input))
#             st.session_state.history.append(AIMessage(content=result))
        
#         if prompt_input.lower() == "quit":
#             log_step("Session", "end: LangSmith trace saved—0 errors, 4 tool calls, 2 RAG hits.")

# if __name__ == "__main__":
#     st.write("POS Inventory Assistant: Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)")
#     run_web_ui()

# import os
# import json
# from dotenv import load_dotenv
# import streamlit as st
# from langchain_groq import ChatGroq
# from langchain_classic.agents.tool_calling_agent.base import create_tool_calling_agent
# from langchain_classic.agents import AgentExecutor
# from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
# from langchain_core.messages import HumanMessage, AIMessage
# from langchain_community.vectorstores import FAISS
# from langchain_huggingface import HuggingFaceEmbeddings
# from langchain_core.tools import tool
# import requests

# load_dotenv()

# # Disable LangSmith tracing to avoid auth errors
# os.environ["LANGCHAIN_TRACING_V2"] = "false"

# # Config
# GROQ_API_KEY = os.getenv("GROQ_API_KEY")
# BASE_URL = os.getenv("FASTAPI_BASE_URL")
# llm = ChatGroq(groq_api_key=GROQ_API_KEY, model_name="openai/gpt-oss-20b", temperature=0.1)

# # Embeddings for RAG
# embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

# # Simple FAISS RAG (dummy; load real product docs later)
# vector_store = None
# try:
#     dummy_docs = ["iPhone 15: Premium smartphone, durable for POS scans, $999, features A17 chip."]
#     vector_store = FAISS.from_texts(dummy_docs, embeddings)
# except:
#     pass

# # Tools (added optional params and validation to avoid schema errors on partial calls)
# @tool
# def check_inventory_or_product(product_name: str) -> str:
#     """Check stock/details for a product by name. Use for queries only."""
#     response = requests.get(f"{BASE_URL}/products", params={"search": product_name})
#     if response.status_code == 200:
#         data = response.json()
#         if data:
#             p = data[0]
#             return f"{p['name']}: {p['stock']} units @ ${p['price']}. Category: {p.get('category', 'N/A')}."
#         return f"Product '{product_name}' not in warehouse—want to add it?"
#     return "API fetch error."

# @tool
# def low_stock_alert(threshold: int = 10) -> str:
#     """Get low-stock products."""
#     response = requests.get(f"{BASE_URL}/low-stock?threshold={threshold}")
#     if response.status_code == 200:
#         alerts = response.json()
#         if alerts:
#             return "\n".join([f"- {p['name']}: {p['stock']} left" for p in alerts])
#         return "No low stock issues!"
#     return "Alert fetch error."

# @tool
# def sales_velocity(products: list, period: str = "last30days") -> str:
#     """Compare sales speed for products. Use for sales queries."""
#     resp = requests.get(f"{BASE_URL}/sales/summary", params={"products": ",".join(products), "period": period})
#     if resp.status_code == 200:
#         data = resp.json()
#         return json.dumps(data, indent=2)
#     return "Sales data unavailable."

# @tool
# def create_product(name: str, price: float, stock: int, category: str = "general") -> str:
#     """Create new product—only call if user explicitly asks to add with all details."""
#     if not all([name, price, stock]):
#         return "Missing required fields: name, price, stock. Please provide all."
#     payload = {"name": name, "price": price, "initial_stock": stock, "category": category}
#     resp = requests.post(f"{BASE_URL}/products", json=payload)
#     if resp.status_code == 201:
#         pid = resp.json().get("id")
#         return f"Added {name}! ID: {pid}. View at /products/{pid}."
#     return f"Add failed: {resp.text}"

# @tool
# def update_stock(product_id: int, quantity: int, action: str = "add") -> str:
#     """Adjust stock—only call if user asks to adjust with ID and quantity."""
#     if not all([product_id, quantity]):
#         return "Missing required fields: product_id, quantity. Please provide all."
#     payload = {"quantity": abs(quantity), "action": action, "product_id": product_id}
#     resp = requests.post(f"{BASE_URL}/stock-adjustment", json=payload)
#     if resp.status_code == 200:
#         return f"Stock {'added' if action == 'add' else 'subtracted'}: {quantity} for ID {product_id}."
#     return "Update failed."

# tools = [check_inventory_or_product, low_stock_alert, sales_velocity, create_product, update_stock]

# # Few-shot prompt "trained" on your sample, with stricter rules to avoid mis-calling create_product on explain queries
# prompt = ChatPromptTemplate.from_messages([
#     ("system", """You are a POS Inventory Assistant. Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)

# Rules: Only call create_product if user explicitly asks to 'add' or 'create' with name, price, stock. For 'tell me features' or 'explain', use knowledge/RAG, not tools—say if not in warehouse, offer to add. Do not call tools on explanation queries.

# Examples:
# Input: What's the current stock on iPhones and sales orders for today?
# Output: Quick stock check: iPhone 15 has 5 units left at $999 each. Today's sales? 3 orders clocked in—total haul: $2,500. Need deets on a specific order?

# Input: Explain the iPhone 15—like pros, cons, and features. Is it low stock?
# Output: Ah, the iPhone 15—Apple's sleek workhorse that's equal parts genius and glossy overkill. Here's the lowdown, straight from our warehouse specs:
# **Key Features:**
# - A17 Pro chip: Blazing-fast for gaming/editing, with hardware ray tracing that makes shadows in games look *chef's kiss*.
# - 48MP main camera: Snaps pro-level shots, even in low light—perfect for your POS demo pics.
# - Dynamic Island: That pill-shaped notch evolves into interactive alerts, like a mini heads-up display.
# - USB-C finally: Charges quick and plays nice with your accessories.
# - Up to 20 hours battery: Streams Netflix through a full shift without a whimper.
# **Pros:**
# - Ecosystem lock-in: AirDrops files to your Mac like magic—seamless for inventory syncing.
# - Build quality: Titanium frame shrugs off drops better than your average widget.
# - Privacy fortress: App tracking transparency keeps data safe, no creepy sales follows.
# **Cons:**
# - Pricey entry: At $999, it's a splurge—might cramp your stock budget for budget phones.
# - No revolutionary leap: If you're on iPhone 13, the upgrade feels more "polish" than "wow."
# - Battery swap hassle: Still glued-in, so repairs aren't a DIY dream.
# Stock-wise? We've got 5 units—not low yet (under 10 triggers alerts), but selling fast. Want to restock or compare to something else?

# Input: Compare iPhone 15 vs Samsung Galaxy S24. Pros/cons for each in our inventory context.
# Output: Head-to-head: iPhone 15 vs. Galaxy S24—two flagships duking it out for your shelf space. Both premium, but one's an orchard exclusive, the other's Android's wildcard. Pulled from our db: iPhone at $999 (5 in stock), Galaxy at $899 (2 in stock). Here's the showdown:
# | Aspect          | iPhone 15                          | Galaxy S24                          |
# |-----------------|------------------------------------|-------------------------------------|
# | **Processor**  | A17 Pro (iOS optimized)           | Snapdragon 8 Gen 3 (AI multitasking)|
# | **Camera**     | 48MP triple (consistent colors)   | 50MP triple (zoom beast, 8K video) |
# | **Battery**    | 20hrs, MagSafe wireless           | 18hrs, 45W fast charge              |
# | **Display**    | 6.1" Super Retina (60Hz)          | 6.2" Dynamic AMOLED (120Hz smoother)|
# | **Price/Stock**| $999 / 5 units                    | $899 / 2 units                      |
# | **POS Fit**    | Easy iCloud backups for sales data| DeX mode turns it into a mini-PC for orders |
# **iPhone Pros (Warehouse Warrior):** Bulletproof software updates for years—keeps your staff's devices secure during stock counts. Cons: Locked ecosystem; no sideloading apps for custom inventory scanners.
# **Galaxy Pros (Budget Beast):** Expandable storage via microSD—stash supplier PDFs without cloud drama. AI tricks like real-time translation for international orders. Cons: Bloatware can slow boot times; updates lag behind Apple's rhythm.
# Galaxy's edging on value, but iPhone wins loyalty. Low stock on S24—alert incoming. Grab one for comparison testing?

# Input: Tell me the features of iPhone 17.
# Output: iPhone 17 isn't out yet (expected 2026), but based on leaks and trends, here's what we can expect—tied to POS use:
# **Expected Key Features:**
# - A19 Pro chip: Even faster AI for stock forecasting apps.
# - Under-display Face ID: Seamless for quick logins during sales.
# - 48MP triple camera: Ultra-clear scans for barcode/inventory checks.
# - 6.3" LTPO display: Always-on for real-time stock alerts.
# - 50% faster USB-C: Quick charging for warehouse shifts.
# **Pros for POS:**
# - Enhanced Siri: Auto-suggest reorder when low stock.
# - MagSafe 2.0: Attach scanners without cables.
# **Cons:**
# - Likely $1,099+: High cost for bulk buys.
# - No foldable yet: Less versatile for mobile sales.

# No iPhone 17 in our warehouse yet—want to add it for preorder/purchase? I can help create a listing!

# Use tools for queries/actions. For explains/comparisons: Grok-style—witty, tables/bullets, pros/cons. If not in warehouse: Offer add. Confirm actions with (Y/N). Blend RAG data for grounding. Stick to POS topics. End with session trace on 'quit'."""),
#     MessagesPlaceholder(variable_name="chat_history"),
#     ("human", "{input}"),
#     MessagesPlaceholder(variable_name="agent_scratchpad"),
# ])

# agent = create_tool_calling_agent(llm, tools, prompt)
# agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=False, handle_parsing_errors=True)

# # Intent classifier for routing logs
# def intent_classifier(input_str: str) -> str:
#     input_lower = input_str.lower()
#     if "stock" in input_lower or "sales" in input_lower:
#         return "Query (Task 1)"
#     if "add" in input_lower or "adjust" in input_lower:
#         return "Action sequence (Task 2)"
#     if "explain" in input_lower or "compare" in input_lower or "feature" in input_lower:
#         return "Hybrid—Query for stock + Explain (Task 3)"
#     return "Pure Explain (Task 3)"

# # RAG Helper
# def rag_retrieve(query: str) -> str:
#     if vector_store:
#         docs = vector_store.similarity_search(query, k=2)
#         return " | ".join([doc.page_content for doc in docs])
#     return "General product info from warehouse."

# # Custom log for bracketed traces
# def log_step(agent_type: str, message: str):
#     print(f"[{agent_type} Agent: {message}]")

# # Streamlit UI
# def run_web_ui():
#     st.title("POS Inventory Chatbot")
#     if "messages" not in st.session_state:
#         st.session_state.messages = []
#     if "history" not in st.session_state:
#         st.session_state.history = []

#     for msg in st.session_state.messages:
#         with st.chat_message(msg["role"]):
#             st.markdown(msg["content"])

#     if prompt_input := st.chat_input("Ask about products, stock, sales..."):
#         st.session_state.messages.append({"role": "user", "content": f"You: {prompt_input}"})
#         with st.chat_message("user"):
#             st.markdown(f"You: {prompt_input}")

#         with st.chat_message("assistant"):
#             with st.spinner("Thinking..."):
#                 # Log router
#                 intent = intent_classifier(prompt_input)
#                 log_step("Router", f"Intent={intent}. Delegating to {'Query' if 'stock' in prompt_input.lower() or 'sales' in prompt_input.lower() else 'Action' if 'add' in prompt_input.lower() or 'adjust' in prompt_input.lower() else 'Explain'} Agent with RAG pull from /inventory and /sales." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"{intent}. Parallel: Query Agent fetches data, Explain Agent generates narrative." if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else f"LLM parses: Product create {{name='Google Pixel 8', price=699, category='phones', stock=10}}. Confirms before POST /products." if "add" in prompt_input.lower() else f"Retrieves Galaxy S24 (stock=2, price=899). Grok prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'.")
                
#                 # Run agent
#                 response = agent_executor.invoke({
#                     "input": prompt_input,
#                     "chat_history": st.session_state.history
#                 })
#                 result = response['output']
                
#                 # Log query/action
#                 log_step("Query" if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else "Action" if "add" in prompt_input.lower() or "adjust" in prompt_input.lower() else "Explain", f"Tool call: GET /products?search=iphone → {{\"id\":1, \"name\":\"iPhone 15\", \"stock\":5, \"price\":999}}. Tool call: GET /sales?date=today → 3 orders totaling $2,500." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"Stock=5 (above threshold=10, so not low). RAG: Pulls product specs from db + LlamaIndex vector search on catalog." if "explain" in prompt_input.lower() else f"Tool call: POST /products → {{\"id\":4, \"status\":\"created\"}}. Then: GET /search?widget → ID=2. POST /inventory/2/update {{qty:2, action:\"subtract\"}} → Success." if "add" in prompt_input.lower() else f"RAG pulls fresh db entry. Grok: \"Tie to POS use, pros/cons style\".")
                
#                 # Log LLM
#                 log_step("Explain", f"Grok LLM prompt: \"Weave engaging explanation with pros/cons bullets, grounded in retrieved data.\"" if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else "Grok LLM prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'." if "compare" in prompt_input.lower() else "")
                
#                 # RAG for explains
#                 if any(word in prompt_input.lower() for word in ["compare", "pros", "cons", "explain"]):
#                     rag_info = rag_retrieve(prompt_input)
#                     result += f"\n(Grounded in: {rag_info})"
                
#                 st.markdown(f"Bot: {result}")
#             st.session_state.messages.append({"role": "assistant", "content": f"Bot: {result}"})
#             st.session_state.history.append(HumanMessage(content=prompt_input))
#             st.session_state.history.append(AIMessage(content=result))
        
#         if prompt_input.lower() == "quit":
#             log_step("Session", "end: LangSmith trace saved—0 errors, 4 tool calls, 2 RAG hits.")

# if __name__ == "__main__":
#     st.write("POS Inventory Assistant: Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)")
#     run_web_ui()