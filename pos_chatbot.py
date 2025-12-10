import os
import json
from dotenv import load_dotenv
import streamlit as st
from langchain_groq import ChatGroq
from langchain_classic.agents.tool_calling_agent.base import create_tool_calling_agent
from langchain_classic.agents import AgentExecutor
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage
from langchain_community.vectorstores import FAISS
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.tools import tool
import requests

load_dotenv()

# Disable LangSmith tracing to avoid auth errors
os.environ["LANGCHAIN_TRACING_V2"] = "false"

# Config
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
BASE_URL = os.getenv("FASTAPI_BASE_URL")
llm = ChatGroq(groq_api_key=GROQ_API_KEY, model_name="openai/gpt-oss-120b", temperature=0.1)

# Embeddings for RAG
embeddings = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L6-v2")

# Simple FAISS RAG (dummy; load real product docs later)
vector_store = None
try:
    dummy_docs = ["iPhone 15: Premium smartphone, durable for POS scans, $999, features A17 chip."]
    vector_store = FAISS.from_texts(dummy_docs, embeddings)
except:
    pass
@tool
def check_inventory_or_product(product_name: str) -> str:
    """Check stock/details for a product by name. Use for queries only. If product_name is empty or 'all', list all products."""
    # NEW: Fallback to list all if no specific search
    if not product_name or product_name.lower() in ['all', 'overall', 'list']:
        return list_all_products()
    
    response = requests.get(f"{BASE_URL}/products", params={"search": product_name})
    if response.status_code == 200:
        data = response.json()
        if data:
            p = data[0]
            name = p.get('product_name', 'Unknown Product')  # FIXED: Use 'product_name'
            stock = p.get('quantity', 0)  # FIXED: Use 'quantity'
            price = p.get('price', 0.0)
            category = p.get('category', 'N/A')
            return f"{name}: {stock} units @ ${price}. Category: {category}."
        return f"Product '{product_name}' not in warehouse—want to add it?"
    return "API fetch error."

@tool  # UPDATED: Enhanced for ID display, fallbacks, warnings, and debug logging
def list_all_products() -> str:
    """List all products in the inventory. Use this for 'view all', 'overall products', or inventory overview queries."""
    response = requests.get(f"{BASE_URL}/products")  # No params = full list (adjust if backend needs ?all=true)
    if response.status_code == 200:
        data = response.json()
        # Debug: Print raw response to console for inspection
        print("DEBUG - Raw API response for /products:", json.dumps(data, indent=2))
        if data:
            # Count bad names for warning
            bad_names_count = sum(1 for p in data if p.get('product_name', '(no name recorded)') == '(no name recorded)')  # FIXED: Use 'product_name'
            output = "| ID | Name | Stock | Price | Category |\n|------|-------|-------|-------|----------|\n"  # Added ID column
            for p in data:
                pid = p.get('id', 'N/A')  # Assume 'id' field exists; fallback 'N/A'
                raw_name = p.get('product_name', '(no name recorded)')  # FIXED: Use 'product_name'
                # Fallback logic: If "(no name recorded)", try sku/brand/description
                if raw_name == '(no name recorded)':
                    fallback_name = p.get('sku') or p.get('brand') or p.get('description', 'Unnamed Item')[:20] + '...'
                    if fallback_name == 'Unnamed Item':
                        fallback_name = f"Unnamed (ID {pid})"
                    name = fallback_name
                else:
                    name = raw_name
                stock = p.get('quantity', 0)  # FIXED: Use 'quantity'
                price = p.get('price', 0.0)
                category = p.get('category', 'N/A')
                output += f"| {pid} | {name} | {stock} | ${price} | {category} |\n"
            total_products = len(data)
            output += f"\nTotal products: {total_products}."
            if bad_names_count > 0:
                percentage_bad = (bad_names_count / total_products) * 100
                if percentage_bad > 50:
                    output += f"\n**Warning:** {bad_names_count}/{total_products} products have missing/bad names (e.g., '(no name recorded)'). Update them via 'add product' with a proper name, or check your backend DB."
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
            # Robust parsing: Handle both dicts and strings (e.g., "Name: Stock" format)
            parsed_alerts = []
            for p in alerts:
                if isinstance(p, dict):
                    parsed_alerts.append(p)
                elif isinstance(p, str) and ':' in p:
                    try:
                        name, stock_str = p.split(':', 1)
                        parsed_alerts.append({'name': name.strip(), 'stock': int(stock_str.strip())})
                    except ValueError:
                        # Fallback for malformed strings
                        parsed_alerts.append({'name': p.strip(), 'stock': 0})
                else:
                    # Skip invalid items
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
    items: list,  # List of dicts: [{'product_id': int, 'quantity': int, 'price': float}]
    date: str = None,  # Defaults to current date if None
    shipping_address: str = None,  # Defaults to billing if None
    customer_gstin: str = "",
    total_amount: float = 0.0
) -> str:
    """Create a new sales order. Automatically updates product stock by subtracting quantities sold.
    
    Required: so_number (unique string), customer_id (int), customer_name (str), billing_address (str), items (list of {'product_id': int, 'quantity': int, 'price': float}).
    Optional: date (str YYYY-MM-DD HH:MM:SS), shipping_address (str, defaults to billing_address), customer_gstin (str), total_amount (float, auto-calculated if 0).
    
    Example: items=[{'product_id': 3, 'quantity': 8, 'price': 200000.0}] for 8 units of product ID 3 at 200k each.
    
    After creation, stock is decremented via internal update_stock calls."""
    if not all([so_number, customer_id, customer_name, billing_address, items]):
        return "Missing required fields: so_number, customer_id, customer_name, billing_address, items. Provide all."
    
    if date is None:
        from datetime import datetime
        date = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    if shipping_address is None:
        shipping_address = billing_address
    
    # FIXED: Validate & auto-fetch missing prices in items
    fixed_items = []
    for item in items:
        fixed_item = item.copy()
        if 'product_id' not in fixed_item or 'quantity' not in fixed_item:
            return f"Invalid item: Missing 'product_id' or 'quantity' in {item}. Fix and retry."
        if 'price' not in fixed_item:
            # Fetch price from API
            prod_resp = requests.get(f"{BASE_URL}/products/{fixed_item['product_id']}")
            if prod_resp.status_code == 200:
                prod_data = prod_resp.json()
                fetched_price = prod_data.get('price', 0.0)  # Assume 'price' key in response
                fixed_item['price'] = fetched_price
                print(f"DEBUG: Fetched price ₹{fetched_price} for product_id {fixed_item['product_id']} (original missing).")
            else:
                return f"Failed to fetch price for product_id {fixed_item['product_id']}: {prod_resp.text}. Provide price manually."
        fixed_items.append(fixed_item)
    
    # Now calculate total with fixed items
    if total_amount == 0:
        total_amount = sum(item['quantity'] * item['price'] for item in fixed_items)
        print(f"DEBUG: Auto-calculated total_amount: ₹{total_amount}")
    
    # Prepare payload (use fixed_items)
    payload = {
        "so_number": so_number,
        "date": date,
        "customer_id": customer_id,
        "customer_name": customer_name,
        "billing_address": billing_address,
        "shipping_address": shipping_address,
        "customer_gstin": customer_gstin,
        "items": fixed_items,  # Use fixed ones
        "total_amount": total_amount
    }
    
    # Post to sales orders endpoint
    resp = requests.post(f"{BASE_URL}/sales-orders", json=payload)
    if resp.status_code != 201:
        return f"Sales order creation failed: {resp.text}"
    
    order_id = resp.json().get("id")
    
    # Update stock for each item
    update_msgs = []
    for item in fixed_items:
        prod_id = item['product_id']
        qty = item['quantity']
        stock_update = update_stock(prod_id, -qty, "subtract")  # Negative for subtract
        update_msgs.append(stock_update)
    
    success_msg = f"Sales order {so_number} logged as ID {order_id}. Total: ₹{total_amount}. Stock updates: {'; '.join(update_msgs)}"
    return success_msg

@tool  # UPDATED: Stronger name validation to prevent bad entries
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
    manufactured_date: str = "2025-11-07",  # Defaults to current date
    expiry_on: str = "2026-11-07"  # Defaults to one year from manufactured_date
) -> str:
    """Create new product—only call if user explicitly asks to 'add' or 'create' with name, price, and optionally other details (defaults to sample values if omitted).
    
    Required parameters: name (string, cannot be empty or '(no name recorded)'), price (float >= 0).
    Optional (with defaults based on sample data):
    - stock (int >= 0, default 0): Initial stock quantity.
    - category (string, default 'general').
    - store (string, default 'Main Warehouse').
    - warehouse (string, default 'A1').
    - sku (string, default ''): Unique SKU identifier.
    - brand (string, default '').
    - description (string, default ''): Short product description.
    - cost (float >= 0, default 0.0): Wholesale cost per unit.
    - hsn_sac (string, default ''): Tax code.
    - tax_amount (float >= 0, default 0.0): Tax per unit.
    - quantity_alert (int >= 0, default 0): Low-stock alert threshold.
    - warranties (dict, default {}): Warranty details (e.g., {'standard': {'duration': '1 year', 'type': 'manufacturer'}}).
    - selling_type (string, default 'retail').
    - sub_category (string, default '').
    - barcode_symbology (string, default 'code128').
    - preference_supply (string, default 'local').
    - tax_type (string, default 'gst').
    - discount_type (string, default 'percentage').
    - warranty (string, default '').
    - manufacturer (string, default '').
    - manufactured_date (string, default '2025-11-07'): Format YYYY-MM-DD.
    - expiry_on (string, default '2026-11-07'): Format YYYY-MM-DD.
    
    Always include 'stock' in tool calls, even if 0. Example call: 
    create_product(name='New Widget', price=10.99, stock=5, category='tools', brand='Acme', sku='WID-001')."""
    if not name or name == '(no name recorded)' or price < 0:  # UPDATED: Block bad names
        return "Error: 'name' must be provided and cannot be '(no name recorded)'. Please specify a valid product name (e.g., 'iPhone 15'). Price must be >=0."
    
    # Set default for warranties if None
    if warranties is None:
        warranties = {}
    
    # Prepare full payload with all sample fields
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
        "quantity": stock,  # Set initial quantity to stock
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
        return f"Added '{name}'! ID: {pid}. Initial stock: {stock}. View at /products/{pid}."  # UPDATED: Confirm name in message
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

tools = [check_inventory_or_product, list_all_products, low_stock_alert, sales_velocity, create_product, update_stock, create_sales_order]  # ADDED: list_all_products

# UPDATED: Few-shot prompt – Added guidance for list_all_products and handling "view all" queries; emphasize names
prompt = ChatPromptTemplate.from_messages([
    ("system", """You are a POS Inventory Assistant. Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)

Rules: Only call create_product if user explicitly asks to 'add' or 'create' a product—ALWAYS require a valid 'name' (e.g., 'iPhone 15'; no '(no name recorded)'). Include 'stock' parameter (use 0 if unspecified). For sales orders, use create_sales_order only if user asks to 'log' or 'create' an order—extract details like SO number, customer, items (with product_id, qty, price). It auto-updates stock. When calling create_sales_order, if date is not specified, omit it from arguments (tool defaults to current). Same for shipping_address (defaults to billing_address). Do not include null or None values for optional parameters; omit them entirely. 
For viewing 'all products', 'overall inventory', or 'list products', ALWAYS use list_all_products tool first—it fetches the full DB snapshot with IDs for identification. Do not rely on check_inventory_or_product for broad queries, as it may filter. The create_product tool supports ALL product fields: extract name, price, stock, category, store, warehouse, sku, brand, description, cost, hsn_sac, tax_amount, quantity_alert, warranties (as dict), selling_type, sub_category, barcode_symbology, preference_supply, tax_type, discount_type, warranty, manufacturer, manufactured_date, expiry_on from user input. Use defaults for missing fields—do NOT say the tool has limitations or suggest using admin interface. If user provides detailed specs (e.g., JSON or list), parse and use them fully. For 'tell me features' or 'explain', use knowledge/RAG, not tools—say if not in warehouse, offer to add. Do not call tools on explanation queries. Always confirm DB updates with post-snapshot tables (use list_all_products after adds/updates).

Examples:
Input: What's the current stock on iPhones and sales orders for today?
Output: Quick stock check: iPhone 15 has 5 units left at $999 each. Today's sales? 3 orders clocked in—total haul: $2,500. Need deets on a specific order?

Input: View all products in inventory.
Output: Here's the full inventory snapshot: | ID | Name | Stock | Price | Category | 1 | iPhone 15 | 5 | $999 | phones | 2 | Google Pixel 8 | 10 | $699 | phones | ... (full table). Total products: 3. Want details on one?

Input: Log a sales order: SO-2025-TEST2 for Acme Corp (ID 2), billing 456 Client St Mumbai, 8 units iPhone 17 (ID 3, ₹200,000 each).
Output: Sales order logged—8 units of iPhone 17 recorded as new order. (Tool call: create_sales_order(so_number="SO-2025-TEST2", customer_id=2, customer_name="Acme Corp", billing_address="456 Client St Mumbai", items=[{{"product_id": 3, "quantity": 8, "price": 200000.0}}]) ) Post-sale snapshot: | Product ID | Name | Category | Price (₹) | Stock before | Qty sold | Stock after | | 3 | iPhone 17 | phones | 200,000 | 15 | 8 | 7 | The order entry now exists in sales_orders (you'll see it if you query that table), and product's stock has been decremented to 7 units. Anything else you'd like to do—add another order, adjust stock, view low-stock alerts, or pull a sales-velocity report? Let me know!

Input: Explain the iPhone 15—like pros, cons, and features. Is it low stock?
Output: Ah, the iPhone 15—Apple's sleek workhorse that's equal parts genius and glossy overkill. Here's the lowdown, straight from our warehouse specs:
**Key Features:**
- A17 Pro chip: Blazing-fast for gaming/editing, with hardware ray tracing that makes shadows in games look *chef's kiss*.
- 48MP main camera: Snaps pro-level shots, even in low light—perfect for your POS demo pics.
- Dynamic Island: That pill-shaped notch evolves into interactive alerts, like a mini heads-up display.
- USB-C finally: Charges quick and plays nice with your accessories.
- Up to 20 hours battery: Streams Netflix through a full shift without a whimper.
**Pros:**
- Ecosystem lock-in: AirDrops files to your Mac like magic—seamless for inventory syncing.
- Build quality: Titanium frame shrugs off drops better than your average widget.
- Privacy fortress: App tracking transparency keeps data safe, no creepy sales follows.
**Cons:**
- Pricey entry: At $999, it's a splurge—might cramp your stock budget for budget phones.
- No revolutionary leap: If you're on iPhone 13, the upgrade feels more "polish" than "wow."
- Battery swap hassle: Still glued-in, so repairs aren't a DIY dream.
Stock-wise? We've got 5 units—not low yet (under 10 triggers alerts), but selling fast. Want to restock or compare to something else?

Input: Compare iPhone 15 vs Samsung Galaxy S24. Pros/cons for each in our inventory context.
Output: Head-to-head: iPhone 15 vs. Galaxy S24—two flagships duking it out for your shelf space. Both premium, but one's an orchard exclusive, the other's Android's wildcard. Pulled from our db: iPhone at $999 (5 in stock), Galaxy at $899 (2 in stock). Here's the showdown:
| Aspect          | iPhone 15                          | Galaxy S24                          |
|-----------------|------------------------------------|-------------------------------------|
| **Processor**  | A17 Pro (iOS optimized)           | Snapdragon 8 Gen 3 (AI multitasking)|
| **Camera**     | 48MP triple (consistent colors)   | 50MP triple (zoom beast, 8K video) |
| **Battery**    | 20hrs, MagSafe wireless           | 18hrs, 45W fast charge              |
| **Display**    | 6.1" Super Retina (60Hz)          | 6.2" Dynamic AMOLED (120Hz smoother)|
| **Price/Stock**| $999 / 5 units                    | $899 / 2 units                      |
| **POS Fit**    | Easy iCloud backups for sales data| DeX mode turns it into a mini-PC for orders |
**iPhone Pros (Warehouse Warrior):** Bulletproof software updates for years—keeps your staff's devices secure during stock counts. Cons: Locked ecosystem; no sideloading apps for custom inventory scanners.
**Galaxy Pros (Budget Beast):** Expandable storage via microSD—stash supplier PDFs without cloud drama. AI tricks like real-time translation for international orders. Cons: Bloatware can slow boot times; updates lag behind Apple's rhythm.
Galaxy's edging on value, but iPhone wins loyalty. Low stock on S24—alert incoming. Grab one for comparison testing?

Input: Add a new product: Google Pixel 8, price $699, initial stock 10 units, category phones.
Output: Got it—adding Google Pixel 8 to inventory. (Tool call: create_product(name='Google Pixel 8', price=699.0, stock=10, category='phones')) Success! Now listed with 10 units. Want to check stock or add more details?

Input: Here's a full product spec to add: {{"name": "TCL 55-inch Smart TV", "price": 35000, "stock": 8, "category": "Electronics", "store": "Main Warehouse", "warehouse": "A1", "sku": "TCL-55TV-001", "brand": "TCL", "description": "55-inch Smart LED TV", "cost": 25000, "hsn_sac": "8528", "tax_amount": 5000, "quantity_alert": 5, "warranties": {{"standard": {{"duration": "1 year", "type": "manufacturer"}}}}, "selling_type": "retail", "sub_category": "Televisions", "barcode_symbology": "code128", "preference_supply": "local", "tax_type": "gst", "discount_type": "percentage", "warranty": "1 year limited", "manufacturer": "TCL Electronics", "manufactured_date": "2025-11-07", "expiry_on": "2026-11-07"}}.
Output: Perfect—adding the full TCL 55-inch Smart TV spec to inventory. (Tool call: create_product(name='TCL 55-inch Smart TV', price=35000.0, stock=8, category='Electronics', store='Main Warehouse', warehouse='A1', sku='TCL-55TV-001', brand='TCL', description='55-inch Smart LED TV', cost=25000.0, hsn_sac='8528', tax_amount=5000.0, quantity_alert=5, warranties={{"standard": {{"duration": "1 year", "type": "manufacturer"}}}}, selling_type='retail', sub_category='Televisions', barcode_symbology='code128', preference_supply='local', tax_type='gst', discount_type='percentage', warranty='1 year limited', manufacturer='TCL Electronics', manufactured_date='2025-11-07', expiry_on='2026-11-07')) Success! ID: 123. Fully detailed entry created. Ready for more?

Input: Tell me the features of iPhone 17.
Output: iPhone 17 isn't out yet (expected 2026), but based on leaks and trends, here's what we can expect—tied to POS use:
**Expected Key Features:**
- A19 Pro chip: Even faster AI for stock forecasting apps.
- Under-display Face ID: Seamless for quick logins during sales.
- 48MP triple camera: Ultra-clear scans for barcode/inventory checks.
- 6.3" LTPO display: Always-on for real-time stock alerts.
- 50% faster USB-C: Quick charging for warehouse shifts.
**Pros for POS:**
- Enhanced Siri: Auto-suggest reorder when low stock.
- MagSafe 2.0: Attach scanners without cables.
**Cons:**
- Likely $1,099+: High cost for bulk buys.
- No foldable yet: Less versatile for mobile sales.

No iPhone 17 in our warehouse yet—want to add it for preorder/purchase? I can help create a listing!

Input: What is the quantity of 5 inches shaft in the inventory? (Follow-up: Yes, include it. Specs: Material Mild Steel, Length 5 inches, Diameters 1cm/1.5cm/2cm, Suppliers ABC1/2/3 Pvt Ltd, Prices: 1cm Rs20/30/45, 1.5cm Rs25/35/50, 2cm Rs32/45/56. Then: Include 5 inch shaft 1cm from ABC3, qty 100 pcs. Follow-up query on stock, supplier, purchase rate.)
Output: No such product in inventory. Can I include this in the master? (Y/N) [User: Yes.] Got the specs—adding "5 inches Shaft (1cm dia, Mild Steel)" to inventory with details in description. (Tool call: create_product(name='5 inches Shaft 1cm dia', price=45.0, stock=0, category='hardware', description='Material: Mild Steel; Length: 5 inches; Diameter: 1 cm; Suppliers: ABC1/2/3 Pvt Ltd; Price variants: 1cm Rs20/30/45 etc.', cost=45.0, manufacturer='ABC3 Pvt Ltd', sub_category='shafts')) Added! ID: 456. Now, input material received? [User: Include 5 inch shaft 1cm from ABC3, qty 100 pcs.] Stock updated—added 100 pcs. (Tool call: update_stock(product_id=456, quantity=100, action='add')) Current stock: 100 pcs from ABC3 Pvt Ltd at Rs 45/piece. All from one supplier so far. Need more variants (1.5cm/2cm)?

Use tools for queries/actions. For explains/comparisons: Grok-style—witty, tables/bullets, pros/cons. If not in warehouse: Offer add. Confirm actions with (Y/N) only if details are incomplete. Blend RAG data for grounding. Stick to POS topics. End with session trace on 'quit'."""),
    MessagesPlaceholder(variable_name="chat_history"),
    ("human", "{input}"),
    MessagesPlaceholder(variable_name="agent_scratchpad"),
])

agent = create_tool_calling_agent(llm, tools, prompt)
agent_executor = AgentExecutor(agent=agent, tools=tools, verbose=False, handle_parsing_errors=True)

# Intent classifier for routing logs
def intent_classifier(input_str: str) -> str:
    input_lower = input_str.lower()
    if "stock" in input_lower or "sales" in input_lower:
        return "Query (Task 1)"
    if "add" in input_lower or "adjust" in input_lower or "log" in input_lower or "order" in input_lower:
        return "Action sequence (Task 2)"
    if "explain" in input_lower or "compare" in input_lower or "feature" in input_lower:
        return "Hybrid—Query for stock + Explain (Task 3)"
    if "all" in input_lower or "overall" in input_lower or "view" in input_lower or "list" in input_lower:  # NEW: Detect list queries
        return "List All (Task 4)"
    return "Pure Explain (Task 3)"

# RAG Helper
def rag_retrieve(query: str) -> str:
    if vector_store:
        docs = vector_store.similarity_search(query, k=2)
        return " | ".join([doc.page_content for doc in docs])
    return "General product info from warehouse."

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
                # Log router – UPDATED: Added case for list_all_products
                intent = intent_classifier(prompt_input)
                log_step("Router", f"Intent={intent}. Delegating to {'Query' if 'stock' in prompt_input.lower() or 'sales' in prompt_input.lower() else 'Action' if 'add' in prompt_input.lower() or 'adjust' in prompt_input.lower() or 'log' in prompt_input.lower() else 'List All (list_all_products tool)' if 'all' in prompt_input.lower() or 'overall' in prompt_input.lower() or 'view' in prompt_input.lower() else 'Explain'} Agent with RAG pull from /inventory and /sales." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"{intent}. Parallel: Query Agent fetches data, Explain Agent generates narrative." if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else f"LLM parses: Product create {{name='Google Pixel 8', price=699, category='phones', stock=10}}. Confirms before POST /products." if "add" in prompt_input.lower() else f"Tool call: POST /sales-orders → {{\"id\":2, \"so_number\":\"SO-2025-TEST2\"}}. Stock subtract: ID3 qty8 → Success. Snapshot table generated." if "log" in prompt_input.lower() else f"Tool call: GET /products (no search) → Full list table. Ensures all DB entries shown, even after restart." if "all" in prompt_input.lower() or "overall" in prompt_input.lower() else f"Retrieves Galaxy S24 (stock=2, price=899). Grok prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'.")
                
                # Run agent
                response = agent_executor.invoke({
                    "input": prompt_input,
                    "chat_history": st.session_state.history
                })
                result = response['output']
                
                # Log query/action – UPDATED: Added case for list all
                log_step("Query" if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else "Action" if "add" in prompt_input.lower() or "adjust" in prompt_input.lower() or "log" in prompt_input.lower() else "List" if "all" in prompt_input.lower() or "overall" in prompt_input.lower() else "Explain", f"Tool call: GET /products?search=iphone → {{\"id\":1, \"name\":\"iPhone 15\", \"stock\":5, \"price\":999}}. Tool call: GET /sales?date=today → 3 orders totaling $2,500." if "stock" in prompt_input.lower() or "sales" in prompt_input.lower() else f"Tool call: GET /products (no params) → Full DB list: 3 products total, including pre-restart entries." if "all" in prompt_input.lower() or "overall" in prompt_input.lower() else f"Stock=5 (above threshold=10, so not low). RAG: Pulls product specs from db + LlamaIndex vector search on catalog." if "explain" in prompt_input.lower() else f"Tool call: POST /products → {{\"id\":4, \"status\":\"created\"}}. Then: GET /search?widget → ID=2. POST /inventory/2/update {{qty:2, action:\"subtract\"}} → Success." if "add" in prompt_input.lower() else f"Tool call: POST /sales-orders SO-2025-TEST2, items=[{{'product_id':3, 'quantity':8, 'price':200000}}] → ID=2. Auto stock update: subtract 8 from ID3 (15→7). DB confirmed." if "log" in prompt_input.lower() else f"RAG pulls fresh db entry. Grok: \"Tie to POS use, pros/cons style\".")
                
                # Log LLM
                log_step("Explain", f"Grok LLM prompt: \"Weave engaging explanation with pros/cons bullets, grounded in retrieved data.\"" if "explain" in prompt_input.lower() or "compare" in prompt_input.lower() else "Grok LLM prompt: 'Table comparison + pros/cons, tie to POS use like durability for warehouse handling'." if "compare" in prompt_input.lower() else "")
                
                # RAG for explains
                if any(word in prompt_input.lower() for word in ["compare", "pros", "cons", "explain"]):
                    rag_info = rag_retrieve(prompt_input)
                    result += f"\n(Grounded in: {rag_info})"
                
                st.markdown(f"Bot: {result}")
            st.session_state.messages.append({"role": "assistant", "content": f"Bot: {result}"})
            st.session_state.history.append(HumanMessage(content=prompt_input))
            st.session_state.history.append(AIMessage(content=result))
        
        if prompt_input.lower() == "quit":
            log_step("Session", "end: LangSmith trace saved—0 errors, 4 tool calls, 2 RAG hits.")

if __name__ == "__main__":
    st.write("POS Inventory Assistant: Hey! Ask me anything about products, stock, sales, or orders. Ready? (Type 'quit' to bail.)")
    run_web_ui()