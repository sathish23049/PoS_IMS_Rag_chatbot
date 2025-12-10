from pydantic import BaseModel, ConfigDict,EmailStr
from typing import List,Optional,Dict,Any
from datetime import date,timedelta
from datetime import datetime
from decimal import Decimal
from fastapi import UploadFile, File

class WarrantyFields(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    warranty: str
    manufacturer: str
    manufactured_date: date
    expiry_on: date

class ProductCreate(BaseModel):
    store: str  # Which store location (e.g., “Downtown”)
    warehouse: str  # Warehouse ID or name
    sku: str  # Stock-keeping unit (unique code)
    brand: str  # Product brand (e.g., “Vivo”)
    description: str  # Short product description
    quantity: int  # Initial quantity (e.g., 30)
    cost: float  # Cost price per unit (for margin calc)
    hsn_sac: str  # HSN/SAC code for tax
    tax_amount: float  # Tax amount per unit
    quantity_alert: int  # Stock level that triggers a low-stock alert
    name: str  # Product name
    price: float  # Selling price
    initial_stock: int  # Initial stock
    category: str  # Category (e.g., "phones")
    # Optional warranties dict (flattened in function)
    warranties: Optional[Dict[str, Any]] = None
    # Other optional fields
    selling_type: Optional[str] = "retail"
    sub_category: Optional[str] = ""
    barcode_symbology: Optional[str] = "code128"
    preference_supply: Optional[str] = "local"
    tax_type: Optional[str] = "gst"
    discount_type: Optional[str] = "percentage"
    warranty: Optional[str] = ""
    manufacturer: Optional[str] = ""
    manufactured_date: Optional[date] = date.today()
    expiry_on: Optional[date] = date.today() + timedelta(days=365)

class ProductResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    store: str
    warehouse: str
    sku: str
    slug: str
    product_name: str
    selling_type: str
    category: str
    sub_category: str
    brand: str
    unit: str
    barcode_symbology: str
    item_code: str
    description: str
    quantity: int
    price: float           # Selling Price
    cost: float | None = None           # ✅ NEW
    hsn_sac: str | None = None         # ✅ NEW
    tax_amount: float | None = None    # ✅ NEW
    preference_supply: str | None = None  # ✅ NEW
    tax_type: str
    discount_type: str
    discount_value: float
    quantity_alert: int
    warranty: str | None = None
    manufacturer: str | None = None
    manufactured_date: date | None = None
    expiry_on: date | None = None

# ✅ UPDATED: Flat structure - SEPARATE COLUMNS in Swagger
class ExpiredProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sku: str
    product_name: str
    manufactured_date: date
    expiry_date: date  # ✅ Renamed for clarity
    days_expired: int  # ✅ NEW: Days since expired
    warranty: str | None = None
    manufacturer: str | None = None

class ExpiredProductList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    expired_products: List[ExpiredProduct]
    total_count: int
    today_date: date

# ... existing schemas ...

# ✅ NEW: Low Stock Schema - SEPARATE COLUMNS
class LowStockProduct(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    warehouse: str
    store: str
    product_name: str
    category: str
    sku: str
    quantity: int
    quantity_alert: int
    shortage: int  # ✅ NEW: How many short

class LowStockList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    low_stock_products: List[LowStockProduct]
    total_count: int
    today_date: date
    critical_threshold: int = 10  # Products with shortage > 10 are CRITICAL

class CategoryCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    category: str
    category_slug: str | None = None
    status: bool = True

class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    category: str
    category_slug: str
    status: bool
    created_on: datetime

class CategoryList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    categories: List[CategoryResponse]
    total_count: int

# ✅ STOCK SCHEMAS (QUANTITY REQUIRED FOR ADD)
class StockCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    warehouse: str
    store: str
    person: str           # Responsible person
    product_name: str      # Product Name
    quantity: int         # ✅ QUANTITY REQUIRED!

class StockUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    warehouse: str | None = None
    store: str | None = None
    person: str | None = None
    product_name: str | None = None
    quantity: int | None = None

class StockResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    warehouse: str
    store: str
    product_name: str
    quantity: int
    date: datetime
    person: str

class StockList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    stocks: List[StockResponse]
    total_count: int

# ✅ STOCK ADJUSTMENT SCHEMAS
class StockAdjustmentCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_name: str          # Product Name
    warehouse: str
    reference_number: str     # Invoice/Transfer #
    store: str
    person: str               # Responsible person
    quantity: int             # Positive=Add, Negative=Remove
    notes: str | None = None

class StockAdjustmentUpdate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    warehouse: str | None = None
    reference_number: str | None = None
    store: str | None = None
    person: str | None = None
    quantity: int | None = None
    notes: str | None = None

class StockAdjustmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    warehouse: str
    store: str
    product_name: str
    quantity: int
    reference_number: str
    date: datetime
    person: str
    notes: str | None = None

class StockAdjustmentList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    adjustments: List[StockAdjustmentResponse]
    total_count: int

# ✅ STOCK TRANSFER SCHEMAS
class StockTransferCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_warehouse: str
    to_warehouse: str
    reference_number: str
    quantity: int
    product_name: str
    notes: str | None = None

class StockTransferBulkImport(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_warehouse: str
    to_warehouse: str
    status: str = "PENDING"
    shipping_details: str | None = None
    description: str | None = None
    # CSV file handled separately

class StockTransferResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    from_warehouse: str
    to_warehouse: str
    product_name: str
    no_of_products: int = 1  # Always 1 for single transfer
    quantity: int
    reference_number: str
    status: str
    date: datetime
    notes: str | None = None

class StockTransferList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    transfers: List[StockTransferResponse]
    total_count: int

class StockTransferSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    from_warehouse: str
    to_warehouse: str
    no_of_products: int
    total_quantity: int
    reference_number: str
    date: datetime

# ✅ PURCHASE SCHEMAS
class PurchaseItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_sku: str
    quantity: int
    cost: float  # Unit Cost
    discount: float = 0
    tax: float = 0

class PurchaseCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    supplier_name: str
    reference: str
    date: datetime | None = None
    items: List[PurchaseItemCreate]  # Multiple products
    order_tax: float = 0
    order_discount: float = 0
    shipping: float = 0
    status: str = "PENDING"
    description: str | None = None

class PurchaseItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_sku: str
    product_name: str
    quantity: int
    cost: float
    discount: float
    tax: float
    tax_amount: float
    unit_cost: float
    total_cost: float

class PurchaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    supplier_name: str
    reference: str
    date: datetime
    status: str
    total: float
    paid: float
    due: float
    payment_status: str
    order_tax: float
    order_discount: float
    shipping: float
    description: str | None = None
    items: List[PurchaseItemResponse] = []

class PurchaseList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    purchases: List[PurchaseResponse]
    total_count: int

# ✅ PURCHASE ORDER SCHEMAS
class PurchaseOrderCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_sku: str
    purchased_amount: float
    purchased_qty: int
    reference: str
    supplier_name: str
    status: str = "PENDING"

class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    product_sku: str
    product_name: str
    purchased_amount: float
    purchased_qty: int
    instock_qty: int
    reference: str
    supplier_name: str
    order_date: datetime
    status: str

class PurchaseOrderList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    orders: List[PurchaseOrderResponse]
    total_count: int

# ✅ PURCHASE RETURN SCHEMAS
class PurchaseReturnItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_sku: str
    quantity: int
    cost: float  # Return cost per unit
    image: str | None = None  # Product image URL

class PurchaseReturnCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    supplier_name: str
    reference: str
    date: datetime | None = None
    items: List[PurchaseReturnItemCreate]
    order_tax: float = 0
    order_discount: float = 0
    shipping: float = 0
    status: str = "PENDING"
    description: str | None = None

class PurchaseReturnItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    product_sku: str
    product_name: str
    image: str | None = None
    quantity: int
    cost: float
    total_cost: float

class PurchaseReturnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    supplier_name: str
    reference: str
    date: datetime
    status: str
    total: float
    paid: float
    due: float
    payment_status: str
    order_tax: float
    order_discount: float
    shipping: float
    description: str | None = None
    items: List[PurchaseReturnItemResponse] = []

class PurchaseReturnList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    returns: List[PurchaseReturnResponse]
    total_count: int

# ✅ PURCHASE ORDER SCHEMAS
class POItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    quantity: int
    unit: str
    unit_price: float
    discount: float = 0
    tax: float = 0

class PurchaseOrderCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    # Company Details
    company_name: str
    company_address: str
    company_contact: str
    company_gstin: str
    
    # PO Header
    po_number: str
    supplier_name: str
    supplier_billing_address: str
    supplier_gstin: str
    supplier_contact_person: str
    payment_terms: str
    expected_delivery_date: datetime
    
    # Order Items
    items: List[POItemCreate]
    
    # Totals (optional - auto-calculated)
    freight_charges: float = 0
    terms_and_conditions: str = ""
    notes: str = ""

class POItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sno: int
    description: str
    quantity: int
    unit: str
    unit_price: float
    discount: float
    tax: float
    total: float

class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    
    # Company Details
    company_name: str
    company_address: str
    company_contact: str
    company_gstin: str
    
    # PO Header
    po_number: str
    po_date: datetime
    supplier_name: str
    supplier_billing_address: str
    supplier_gstin: str
    supplier_contact_person: str
    payment_terms: str
    expected_delivery_date: datetime
    status: str
    
    # Order Items
    items: List[POItemResponse] = []
    
    # Totals
    subtotal: float
    discount: float
    tax: float
    freight_charges: float
    grand_total: float
    
    # Notes
    terms_and_conditions: str
    notes: str

class PurchaseOrderList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    orders: List[PurchaseOrderResponse]
    total_count: int

class PurchaseItemBase(BaseModel):
    product_sku: str
    quantity: int
    cost: float
    discount: float = 0
    tax: float = 0

class PurchaseItemCreate(PurchaseItemBase):
    pass

class PurchaseItemResponse(PurchaseItemBase):
    product_name: str
    tax_amount: float
    unit_cost: float
    total_cost: float
    
    class Config:
        from_attributes = True

class PurchaseReturnItemBase(BaseModel):
    product_sku: str
    quantity: int
    cost: float
    image: Optional[str] = None

class PurchaseReturnItemCreate(PurchaseReturnItemBase):
    pass

class PurchaseReturnItemResponse(PurchaseReturnItemBase):
    product_name: str
    total_cost: float
    
    class Config:
        from_attributes = True

class DebitNoteItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    quantity: int
    unit_price: float
    # amount auto-calculated in CRUD

class DebitNoteCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    debit_note_number: str
    original_po_number: str | None = None
    original_invoice_date: datetime | None = None
    supplier_name: str
    reason_for_issue: str
    items: List[DebitNoteItemCreate]
    gst: float = 0
    remarks: str = ""
    authorised_signatory: str = ""
    status: str = "PENDING"

class DebitNoteItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sno: int
    description: str
    quantity: int
    unit_price: float
    amount: float

class DebitNoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    debit_note_number: str
    date: datetime
    original_po_number: str | None = None
    original_invoice_date: datetime | None = None
    supplier_name: str
    reason_for_issue: str
    total_amount: float
    gst: float
    total_credit: float
    remarks: str
    authorised_signatory: str
    status: str
    items: List[DebitNoteItemResponse] = []

class DebitNoteList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    debit_notes: List[DebitNoteResponse]
    total_count: int

class SalesOrderItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    quantity: int
    unit: str
    unit_price: float
    discount: float = 0
    tax: float = 0
    # total auto-calculated in CRUD

class SalesOrderCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    so_number: str
    customer_name: str
    billing_address: str
    shipping_address: str
    customer_gstin: str | None = None
    salesperson: str
    payment_terms: str
    expected_delivery_date: datetime
    items: List[SalesOrderItemCreate]
    terms_and_conditions: str = ""

class SalesOrderItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sno: int
    description: str
    quantity: int
    unit: str
    unit_price: float
    discount: float
    tax: float
    total: float

class SalesOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    so_number: str
    date: datetime
    customer_name: str
    billing_address: str
    shipping_address: str
    customer_gstin: str | None = None
    salesperson: str
    payment_terms: str
    expected_delivery_date: datetime
    subtotal: float
    discount: float
    tax: float
    delivery_charges: float = 0
    grand_total: float
    terms_and_conditions: str
    status: str
    items: List[SalesOrderItemResponse] = []

class SalesOrderList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sales_orders: List[SalesOrderResponse]
    total_count: int

class SalesReturnItemCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str  # Product name (searchable)
    quantity: int
    cost: float  # Cost per unit
    # total_cost auto-calculated

class SalesReturnCreate(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    customer_name: str
    reference: str
    date: datetime | None = None
    items: List[SalesReturnItemCreate]
    order_tax: float = 0
    order_discount: float = 0
    shipping: float = 0
    status: str = "PENDING"
    description: str = ""

class SalesReturnItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    description: str
    quantity: int
    cost: float
    total_cost: float

class SalesReturnResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: str
    date: datetime
    customer_name: str
    order_tax: float
    order_discount: float
    shipping: float
    total: float
    paid: float
    due: float
    payment_status: str
    status: str
    description: str
    items: List[SalesReturnItemResponse] = []

class SalesReturnList(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sales_returns: List[SalesReturnResponse]
    total_count: int

class CreditNoteItemBase(BaseModel):
    description: str
    quantity: int
    unit_price: float
    amount: Optional[float] = None

class CreditNoteItemCreate(CreditNoteItemBase):
    pass

class CreditNoteItemResponse(CreditNoteItemBase):
    sno: int

    class Config:
        from_attributes = True

class CreditNoteBase(BaseModel):
    credit_note_number: str
    original_po_number: Optional[str] = None
    original_invoice_date: Optional[datetime] = None
    customer_name: str
    reason_for_issue: str
    total_amount: float
    gst: float
    total_credit: float
    remarks: Optional[str] = None
    authorised_signatory: Optional[str] = None
    status: str = "PENDING"

class CreditNoteCreate(CreditNoteBase):
    items: List[CreditNoteItemCreate]

class CreditNoteResponse(CreditNoteBase):
    id: int
    date: datetime
    items: List[CreditNoteItemResponse]

    class Config:
        from_attributes = True

class CreditNoteList(BaseModel):
    credit_notes: List[CreditNoteResponse]
    total_count: int

    class Config:
        from_attributes = True

class CustomerBase(BaseModel):
    first_name: str
    last_name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    country: str
    postal_code: str
    status: str = "Active"

class CustomerCreate(CustomerBase):
    image: Optional[UploadFile] = File(None)  # For image upload

class CustomerUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    status: Optional[str] = None

class CustomerListItem(BaseModel):
    code: Optional[str] = None
    customer: str  # Combined first + last name
    email: Optional[str] = None
    phone: Optional[str] = None
    country: Optional[str] = None
    status: str

    model_config = ConfigDict(from_attributes=True)

class CustomerResponse(BaseModel):
    id: int
    code: str
    first_name: str
    last_name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    country: str
    postal_code: str
    image_url: Optional[str] = None  # Path to uploaded image
    created_on: datetime
    status: str

    class Config:
        from_attributes = True

class SupplierBase(BaseModel):
    first_name: str
    last_name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    country: str
    postal_code: str
    status: str = "Active"

class SupplierCreate(SupplierBase):
    image: Optional[UploadFile] = File(None)  # For image upload

class SupplierUpdate(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    status: Optional[str] = None

class SupplierListItem(BaseModel):
    code: Optional[str] = None
    supplier: str  # Combined first + last name
    email: Optional[str] = None
    phone: Optional[str] = None
    country: Optional[str] = None
    status: str

    model_config = ConfigDict(from_attributes=True)

class SupplierResponse(BaseModel):
    id: int
    code: str
    first_name: str
    last_name: str
    email: str
    phone: str
    address: str
    city: str
    state: str
    country: str
    postal_code: str
    image_url: Optional[str] = None  # Path to uploaded image
    created_on: datetime
    status: str

    model_config = ConfigDict(from_attributes=True)

class WarehouseBase(BaseModel):
    name: str
    contact_person: str
    email: str
    phone: str
    phone_work: Optional[str] = None
    address: str
    city: str
    state: str
    country: str
    postal_code: str
    status: str = "Active"

class WarehouseCreate(WarehouseBase):
    pass

class WarehouseUpdate(BaseModel):
    name: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    phone_work: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    postal_code: Optional[str] = None
    status: Optional[str] = None

class WarehouseListItem(BaseModel):
    name: str
    contact_person: str
    phone: str
    total_products: int
    stock: int
    qty: int
    created_on: datetime
    status: str

    model_config = ConfigDict(from_attributes=True)

class WarehouseResponse(BaseModel):
    id: int
    name: str
    contact_person: str
    phone: str
    total_products: int
    stock: int
    qty: int
    created_on: datetime
    status: str

    model_config = ConfigDict(from_attributes=True)