# ai_agent.py (Updated with Anthropic Claude Integration)
import json
import re
from datetime import datetime, date, timedelta
from typing import Dict, Any
from sqlalchemy.orm import Session
from crud import create_product  # Your CRUD func
import anthropic
import logging

logger = logging.getLogger(__name__)

# Initialize Anthropic client
client = anthropic.Anthropic(api_key="YOUR_ANTHROPIC_API_KEY")  # Set via env var: os.getenv('ANTHROPIC_API_KEY')

async def process_with_ai_agent(filled_text: str, db: Session) -> str:
    """
    LLM-Powered Agent using Anthropic Claude:
    - Parses user input to schema (freeform or JSON).
    - Validates, fills gaps, reasons on suggestions.
    - Creates product via CRUD.
    - Generates engaging confirmation.
    """
    # Strip prefix for raw input
    if filled_text.startswith("add_product_data:"):
        raw_input = filled_text.split(":", 1)[1].strip()
    else:
        raw_input = filled_text

    # Step 1: Claude for Parsing + Validation + Completion
    schema_example = {
        "store": "string",
        "warehouse": "string",
        "sku": "string",
        "slug": "string",
        "product_name": "string (required)",
        "selling_type": "string",
        "category": "string",
        "sub_category": "string",
        "brand": "string",
        "unit": "string",
        "barcode_symbology": "string",
        "item_code": "string",
        "description": "string",
        "quantity": 0,
        "price": 0,
        "cost": 0,
        "hsn_sac": "string",
        "tax_amount": 0,
        "preference_supply": "string",
        "tax_type": "string",
        "discount_type": "string",
        "discount_value": 0,
        "quantity_alert": 0,
        "warranties": {
            "warranty": "string",
            "manufacturer": "string",
            "manufactured_date": date.today().isoformat(),
            "expiry_on": (date.today() + timedelta(days=365)).isoformat()
        }
    }
    parse_prompt = f"""
    Parse this user input into the exact schema below as JSON only (no extra text). Fill missing fields with smart defaults (e.g., infer category/brand from name, dates today +1 year, tax_type 'gst').
    Validate: product_name required, quantity >0, expiry not past. If invalid, output {{"error": "reason", "fix": "suggestion"}} instead.
    Input: {raw_input}
    Schema (follow exactly):
    {json.dumps(schema_example, indent=2)}
    """

    try:
        msg = client.messages.create(
            model="claude-3-5-sonnet-20240620",  # Or "claude-3-haiku-20240307" for faster/cheaper
            max_tokens=1000,
            temperature=0.1,  # Low for precise JSON
            messages=[{"role": "user", "content": parse_prompt}]
        )
        parsed_str = msg.content[0].text.strip()
        parsed = json.loads(parsed_str)
        logger.info(f"Claude parsed: {parsed.get('product_name', 'N/A')}")
    except (json.JSONDecodeError, KeyError) as e:
        logger.error(f"Parse failed: {e}")
        return "❌ Claude couldn't parse—try clearer details (e.g., 'product_name: Test Widget, quantity: 10')."

    # Handle errors from Claude
    if 'error' in parsed:
        return f"❌ {parsed['error']}\n💡 Suggestion: {parsed.get('fix', 'Resubmit with required fields')}"

    # Flatten warranties
    warranties = parsed.pop('warranties', {})
    parsed.update(warranties)

    # Coerce types (Claude outputs strings; fix nums/dates)
    num_fields = ['quantity', 'price', 'cost', 'tax_amount', 'discount_value', 'quantity_alert']
    for field in num_fields:
        if field in parsed:
            parsed[field] = float(parsed[field]) if parsed[field] else 0.0
    for field in ['manufactured_date', 'expiry_on']:
        if field in parsed and parsed[field]:
            try:
                parsed[field] = date.fromisoformat(parsed[field])
            except ValueError:
                parsed[field] = date(2025, 11, 3)

    # Step 2: Create via CRUD
    try:
        db_product = create_product(db=db, obj_in=parsed)
    except Exception as e:
        if db.in_transaction():
            db.rollback()
        logger.error(f"Create failed: {e}")
        return f"❌ Add failed: {str(e)}. Check fields and try again."

    # Step 3: Claude for Engaging Summary
    summary_prompt = f"""
    Generate a concise, engaging confirmation message for adding this product:
    - Name: {parsed['product_name']}
    - ID: {db_product.id}
    - Qty: {parsed['quantity']}
    - Price: ${parsed['price']}
    - Warehouse: {parsed.get('warehouse', 'N/A')}
    - Expiry: {parsed.get('expiry_on', 'N/A')}
    Keep it friendly, include a tip/action (e.g., 'Check stock!'), under 100 words.
    """

    try:
        summary_msg = client.messages.create(
            model="claude-3-5-sonnet-20240620",
            max_tokens=200,
            temperature=0.7,  # Higher for natural tone
            messages=[{"role": "user", "content": summary_prompt}]
        )
        summary = summary_msg.content[0].text.strip()
    except Exception as e:
        logger.warning(f"Summary failed: {e}")
        summary = f"✅ '{parsed['product_name']}' added! ID: {db_product.id}, {parsed['quantity']} units in {parsed.get('warehouse', 'N/A')}. Check /products! 🚀"

    return f"Processing complete...\n{summary}"