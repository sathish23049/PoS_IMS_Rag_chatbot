from sqlalchemy import Column, Integer, String, Float, Date, ForeignKey, Boolean, DateTime, Text, DECIMAL
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy.sql import func
from datetime import datetime
from pydantic import BaseModel
from typing import List, Dict
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()

class Product(Base):
    __tablename__ = "products"

    # Primary Key: Explicitly set to ensure mapper assembly
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    # Your fields, all nullable with defaults where sensible
    store = Column(String(100), nullable=True, default='')
    warehouse = Column(String(100), nullable=True, default='')
    sku = Column(String(50), unique=True, nullable=True, default='')
    slug = Column(String(100), unique=True, nullable=True, default='')
    product_name = Column(String(200), nullable=True, default='')
    selling_type = Column(String(50), nullable=True, default='retail')
    category = Column(String(100), nullable=True, default='general')
    sub_category = Column(String(100), nullable=True, default='')
    brand = Column(String(100), nullable=True, default='')
    unit = Column(String(50), nullable=True, default='unit')
    barcode_symbology = Column(String(50), nullable=True, default='code128')
    item_code = Column(String(50), nullable=True, default='')
    description = Column(String(500), nullable=True, default='')
    quantity = Column(Integer, default=0, nullable=True)
    price = Column(Float, nullable=True, default=0.0)  # Selling Price
    
    # NEW FIELDS (all nullable)
    cost = Column(Float, nullable=True, default=0.0)  # Cost Price
    hsn_sac = Column(String(20), nullable=True, default='')
    tax_amount = Column(Float, nullable=True, default=0.0)  # Tax Amount
    preference_supply = Column(String(100), nullable=True, default='local')  # Preference Supply
    
    tax_type = Column(String(50), nullable=True, default='gst')
    discount_type = Column(String(50), nullable=True, default='percentage')
    discount_value = Column(Float, default=0.0, nullable=True)
    quantity_alert = Column(Integer, default=0, nullable=True)
    warranty = Column(String(100), nullable=True, default='')
    manufacturer = Column(String(200), nullable=True, default='')
    manufactured_date = Column(Date, nullable=True)
    expiry_on = Column(Date, nullable=True)

    # Optional: Relationships (uncomment if you add Order model)
    # orders = relationship("Order", back_populates="product", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Product(id={self.id}, product_name='{self.product_name}', price={self.price})>"
class Category(Base):
    __tablename__ = "categories"
    
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String(100), nullable=False)
    category_slug = Column(String(100), unique=True, nullable=False)
    status = Column(Boolean, default=True)  # True=Active, False=Inactive
    created_on = Column(DateTime, default=func.now())

class StockTransaction(Base):
    __tablename__ = "stock_transactions"
    
    id = Column(Integer, primary_key=True, index=True)
    warehouse = Column(String(100), nullable=False)
    store = Column(String(100), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_sku = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)
    date = Column(DateTime, default=func.now())
    person = Column(String(100), nullable=False)  # Responsible person
    transaction_type = Column(String(20), default="ADD")
    
    # Relationships
    product = relationship("Product")

class StockAdjustment(Base):
    __tablename__ = "stock_adjustments"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_sku = Column(String(50), nullable=False)
    warehouse = Column(String(100), nullable=False)
    store = Column(String(100), nullable=False)
    quantity = Column(Integer, nullable=False)
    reference_number = Column(String(100), nullable=False)  # Invoice/Transfer #
    person = Column(String(100), nullable=False)
    notes = Column(String(500))
    date = Column(DateTime, default=func.now())
    adjustment_type = Column(String(20), default="ADJUSTMENT")  # ADJUSTMENT, DAMAGE, TRANSFER
    
    # Relationships
    product = relationship("Product")

class StockTransfer(Base):
    __tablename__ = "stock_transfers"
    
    id = Column(Integer, primary_key=True, index=True)
    from_warehouse = Column(String(100), nullable=False)  # From Warehouse
    to_warehouse = Column(String(100), nullable=False)    # To Warehouse
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_sku = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)            # Quantity Transferred
    reference_number = Column(String(100), nullable=False)
    notes = Column(String(500))
    status = Column(String(20), default="PENDING")        # PENDING, SHIPPED, RECEIVED
    shipping_details = Column(String(500))
    date = Column(DateTime, default=func.now())
    
    # Relationships
    product = relationship("Product")

class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True)  # e.g., SU001 - Add this line
    first_name = Column(String, index=True)
    last_name = Column(String, index=True)
    supplier_name = Column(String(200), nullable=False)  # Denormalized (first + last)
    email = Column(String, unique=True)
    phone = Column(String)
    address = Column(String(500))
    city = Column(String)
    state = Column(String)
    country = Column(String)
    postal_code = Column(String)
    image_path = Column(String, nullable=True)  # Store image file path
    status = Column(String, default="Active")
    created_on = Column(DateTime, default=datetime.utcnow)

    # Relationships (keep existing)
    purchases = relationship("Purchase", back_populates="supplier")
    purchase_returns = relationship("PurchaseReturn", back_populates="supplier")
    purchase_orders = relationship("PurchaseOrder", back_populates="supplier")

class Purchase(Base):
    __tablename__ = "purchases"
    
    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    supplier_name = Column(String(200), nullable=False)  # Denormalized
    reference = Column(String(100), nullable=False, unique=True)
    date = Column(DateTime, default=func.now())
    status = Column(String(20), default="PENDING")  # PENDING, RECEIVED, PAID
    order_tax = Column(Float, default=0)
    order_discount = Column(Float, default=0)
    shipping = Column(Float, default=0)
    total = Column(Float, nullable=False)
    paid = Column(Float, default=0)
    due = Column(Float, default=0)
    description = Column(String(500))
    payment_status = Column(String(20), default="UNPAID")  # UNPAID, PARTIAL, PAID
    
    # Relationships
    supplier = relationship("Supplier", back_populates="purchases")
    items = relationship("PurchaseItem", back_populates="purchase", cascade="all, delete-orphan")

class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    
    id = Column(Integer, primary_key=True, index=True)
    purchase_id = Column(Integer, ForeignKey("purchases.id"), nullable=False)
    product_sku = Column(String(50), nullable=False)
    product_name = Column(String(200), nullable=False)  # Denormalized
    quantity = Column(Integer, nullable=False)
    cost = Column(Float, nullable=False)  # Unit Cost
    discount = Column(Float, default=0)
    tax = Column(Float, default=0)
    tax_amount = Column(Float, default=0)
    unit_cost = Column(Float, nullable=False)
    total_cost = Column(Float, nullable=False)
    
    # Relationships
    purchase = relationship("Purchase", back_populates="items")

# Consolidated PurchaseOrder: Full PO with header, supplier details, totals, and line items
class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    
    id = Column(Integer, primary_key=True, index=True)
    
    # Company Details
    company_name = Column(String(200), nullable=False)
    company_address = Column(String(500))
    company_contact = Column(String(20))
    company_gstin = Column(String(15))
    
    # PO Header
    po_number = Column(String(100), unique=True, nullable=False)
    po_date = Column(DateTime, default=func.now())
    
    # Supplier Details
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    supplier_name = Column(String(200), nullable=False)
    supplier_billing_address = Column(String(500))
    supplier_gstin = Column(String(15))
    supplier_contact_person = Column(String(100))
    payment_terms = Column(String(200))
    expected_delivery_date = Column(DateTime)
    
    # Totals
    subtotal = Column(Float, nullable=False, default=0.0)
    discount = Column(Float, default=0.0)
    tax = Column(Float, default=0.0)
    freight_charges = Column(Float, default=0.0)
    grand_total = Column(Float, nullable=False, default=0.0)
    
    # Status & Notes
    status = Column(String(20), default="DRAFT")  # DRAFT, SENT, APPROVED, RECEIVED
    terms_and_conditions = Column(Text)
    notes = Column(String(500))
    
    # Relationships
    supplier = relationship("Supplier", back_populates="purchase_orders")
    items = relationship("PurchaseOrderItem", back_populates="purchase_order", cascade="all, delete-orphan")

class PurchaseOrderItem(Base):
    __tablename__ = "purchase_order_items"
    
    id = Column(Integer, primary_key=True, index=True)
    purchase_order_id = Column(Integer, ForeignKey("purchase_orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"))  # Optional link to Product
    product_sku = Column(String(50))
    product_name = Column(String(200))  # Denormalized
    description = Column(String(500), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit = Column(String(50), nullable=False)
    unit_price = Column(Float, nullable=False)  # Cost price
    discount = Column(Float, default=0.0)
    tax = Column(Float, default=0.0)
    total_cost = Column(Float, nullable=False, default=0.0)
    
    # Relationships
    purchase_order = relationship("PurchaseOrder", back_populates="items")
    product = relationship("Product")

class PurchaseReturn(Base):
    __tablename__ = "purchase_returns"
    
    id = Column(Integer, primary_key=True, index=True)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"), nullable=False)
    supplier_name = Column(String(200), nullable=False)  # Denormalized
    reference = Column(String(100), nullable=False, unique=True)
    date = Column(DateTime, default=func.now())
    status = Column(String(20), default="PENDING")  # PENDING, PROCESSED, PAID
    order_tax = Column(Float, default=0)
    order_discount = Column(Float, default=0)
    shipping = Column(Float, default=0)
    total = Column(Float, nullable=False)
    paid = Column(Float, default=0)
    due = Column(Float, default=0)
    description = Column(String(500))
    payment_status = Column(String(20), default="UNPAID")  # UNPAID, PARTIAL, PAID
    
    # Relationships
    supplier = relationship("Supplier", back_populates="purchase_returns")
    items = relationship("PurchaseReturnItem", back_populates="purchase_return", cascade="all, delete-orphan")

class PurchaseReturnItem(Base):
    __tablename__ = "purchase_return_items"
    
    id = Column(Integer, primary_key=True, index=True)
    purchase_return_id = Column(Integer, ForeignKey("purchase_returns.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    product_sku = Column(String(50), nullable=False)
    product_name = Column(String(200), nullable=False)
    image = Column(String(500))  # Product image URL
    quantity = Column(Integer, nullable=False)
    cost = Column(Float, nullable=False)  # Return cost per unit
    total_cost = Column(Float, nullable=False)
    
    # Relationships
    purchase_return = relationship("PurchaseReturn", back_populates="items")
    product = relationship("Product")

class DebitNote(Base):
    __tablename__ = "debit_notes"
    
    id = Column(Integer, primary_key=True, index=True)
    debit_note_number = Column(String(100), unique=True, nullable=False)
    date = Column(DateTime, default=func.now())
    original_po_number = Column(String(100))  # Optional link to PO
    original_invoice_date = Column(DateTime)
    supplier_id = Column(Integer, ForeignKey("suppliers.id"))
    supplier_name = Column(String(200), nullable=False)  # Denormalized
    reason_for_issue = Column(Text)
    total_amount = Column(Float, default=0.0)
    gst = Column(Float, default=0.0)
    total_credit = Column(Float, default=0.0)
    remarks = Column(Text)
    authorised_signatory = Column(String(100))
    status = Column(String(20), default="PENDING")  # PENDING, APPROVED, PROCESSED
    
    # Relationships
    supplier = relationship("Supplier")
    items = relationship("DebitNoteItem", back_populates="debit_note", cascade="all, delete-orphan")

class DebitNoteItem(Base):
    __tablename__ = "debit_note_items"
    
    id = Column(Integer, primary_key=True, index=True)
    debit_note_id = Column(Integer, ForeignKey("debit_notes.id"), nullable=False)
    sno = Column(Integer)  # Serial number
    description = Column(String(500), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)  # quantity * unit_price
    
    # Relationships
    debit_note = relationship("DebitNote", back_populates="items")

class SalesOrder(Base):
    __tablename__ = "sales_orders"
    
    id = Column(Integer, primary_key=True, index=True)
    so_number = Column(String(100), unique=True, nullable=False)
    date = Column(DateTime, default=func.now())
    customer_id = Column(Integer, ForeignKey("customers.id"))  # Assume Customer model exists; add if not
    customer_name = Column(String(200), nullable=False)  # Denormalized (first + last name)
    billing_address = Column(Text)
    shipping_address = Column(Text)
    customer_gstin = Column(String(15))
    salesperson = Column(String(100))
    payment_terms = Column(String(200))
    expected_delivery_date = Column(DateTime)
    subtotal = Column(Float, default=0.0)
    discount = Column(Float, default=0.0)
    tax = Column(Float, default=0.0)
    delivery_charges = Column(Float, default=0.0)
    grand_total = Column(Float, default=0.0)
    terms_and_conditions = Column(Text)
    status = Column(String(20), default="PENDING")  # PENDING, CONFIRMED, SHIPPED, DELIVERED
    
    # Relationships
    customer = relationship("Customer")
    items = relationship("SalesOrderItem", back_populates="sales_order", cascade="all, delete-orphan")

class SalesOrderItem(Base):
    __tablename__ = "sales_order_items"
    
    id = Column(Integer, primary_key=True, index=True)
    sales_order_id = Column(Integer, ForeignKey("sales_orders.id"), nullable=False)
    sno = Column(Integer)  # Serial number
    description = Column(String(500), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit = Column(String(50))
    unit_price = Column(Float, nullable=False)
    discount = Column(Float, default=0.0)
    tax = Column(Float, default=0.0)
    total = Column(Float, nullable=False)  # quantity * (unit_price - discount + tax)
    
    # Relationships
    sales_order = relationship("SalesOrder", back_populates="items")

class SalesReturn(Base):
    __tablename__ = "sales_returns"
    
    id = Column(Integer, primary_key=True, index=True)
    reference = Column(String(100), unique=True, nullable=False)
    date = Column(DateTime, default=func.now())
    customer_id = Column(Integer, ForeignKey("customers.id"))
    customer_name = Column(String(200), nullable=False)  # Denormalized
    order_tax = Column(Float, default=0.0)
    order_discount = Column(Float, default=0.0)
    shipping = Column(Float, default=0.0)
    total = Column(Float, default=0.0)
    paid = Column(Float, default=0.0)
    due = Column(Float, default=0.0)
    payment_status = Column(String(20), default="UNPAID")  # UNPAID, PARTIAL, PAID
    status = Column(String(20), default="PENDING")  # PENDING, PROCESSED, REFUNDED
    description = Column(Text)
    
    # Relationships
    customer = relationship("Customer")
    items = relationship("SalesReturnItem", back_populates="sales_return", cascade="all, delete-orphan")

class SalesReturnItem(Base):
    __tablename__ = "sales_return_items"
    
    id = Column(Integer, primary_key=True, index=True)
    sales_return_id = Column(Integer, ForeignKey("sales_returns.id"), nullable=False)
    description = Column(String(500), nullable=False)  # Product name/description
    quantity = Column(Integer, nullable=False)
    cost = Column(Float, nullable=False)  # Cost per unit (replaces net unit price)
    total_cost = Column(Float, nullable=False)  # quantity * cost
    
    # Relationships
    sales_return = relationship("SalesReturn", back_populates="items")

class CreditNote(Base):
    __tablename__ = "credit_notes"
    
    id = Column(Integer, primary_key=True, index=True)
    credit_note_number = Column(String(100), unique=True, nullable=False)
    date = Column(DateTime, default=func.now())
    original_po_number = Column(String(100))  # Optional link to PO
    original_invoice_date = Column(DateTime)
    customer_id = Column(Integer, ForeignKey("customers.id"))
    customer_name = Column(String(200), nullable=False)  # Denormalized
    reason_for_issue = Column(Text)
    total_amount = Column(Float, default=0.0)
    gst = Column(Float, default=0.0)
    total_credit = Column(Float, default=0.0)
    remarks = Column(Text)
    authorised_signatory = Column(String(100))
    status = Column(String(20), default="PENDING")  # PENDING, APPROVED, PROCESSED
    
    # Relationships
    customer = relationship("Customer")
    items = relationship("CreditNoteItem", back_populates="credit_note", cascade="all, delete-orphan")

class CreditNoteItem(Base):
    __tablename__ = "credit_note_items"
    
    id = Column(Integer, primary_key=True, index=True)
    credit_note_id = Column(Integer, ForeignKey("credit_notes.id"), nullable=False)
    sno = Column(Integer)  # Serial number
    description = Column(String(500), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    amount = Column(Float, nullable=False)  # quantity * unit_price
    
    # Relationships
    credit_note = relationship("CreditNote", back_populates="items")

# class Customer(Base):
#     __tablename__ = "customers"
#     __table_args__ = {'extend_existing': True}

#     id = Column(Integer, primary_key=True, index=True)
#     code = Column(String, unique=True, index=True)  # e.g., CU001
#     first_name = Column(String, index=True)
#     last_name = Column(String, index=True)
#     email = Column(String, unique=True)
#     phone = Column(String)
#     address = Column(Text)
#     city = Column(String)
#     state = Column(String)
#     country = Column(String)
#     postal_code = Column(String)
#     image_path = Column(String, nullable=True)  # Store image file path
#     status = Column(String, default="Active")
#     created_on = Column(DateTime, default=datetime.utcnow)

#     # Property for customer_name (for compatibility with existing denormalized fields)
#     @property
#     def customer_name(self):
#         return f"{self.first_name or ''} {self.last_name or ''}".strip()

#     # Relationships (add as needed)
#     sales_orders = relationship("SalesOrder", back_populates="customer")
#     sales_returns = relationship("SalesReturn", back_populates="customer")
#     credit_notes = relationship("CreditNote", back_populates="customer")

# # Update relationships in SalesOrder, SalesReturn, CreditNote to back_populates="customer"
# # (Already done above, but ensure in code)

# # Create all tables (only once)
# from database import engine
# Base.metadata.create_all(bind=engine)

# class Warehouse(Base):
#     __tablename__ = "warehouses"

#     id = Column(Integer, primary_key=True, index=True)
#     name = Column(String, index=True)
#     contact_person = Column(String)
#     email = Column(String)
#     phone = Column(String)
#     phone_work = Column(String, nullable=True)
#     address = Column(String)
#     city = Column(String)
#     state = Column(String)
#     country = Column(String)
#     postal_code = Column(String)
#     status = Column(String, default="Active")
#     created_on = Column(DateTime, default=datetime.utcnow)

class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = {'extend_existing': True}

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String, unique=True, index=True)  # e.g., CU001
    first_name = Column(String, index=True)
    last_name = Column(String, index=True)
    customer_name = Column(String(200), nullable=False)  # Denormalized column for name
    email = Column(String, unique=True)
    phone = Column(String)
    address = Column(Text)
    city = Column(String)
    state = Column(String)
    country = Column(String)
    postal_code = Column(String)
    image_path = Column(String, nullable=True)  # Store image file path
    status = Column(String, default="Active")
    created_on = Column(DateTime, default=datetime.utcnow)

    # No @property or @setter for customer_name - set it directly in CRUD

    # Relationships
    sales_orders = relationship("SalesOrder", back_populates="customer")
    sales_returns = relationship("SalesReturn", back_populates="customer")
    credit_notes = relationship("CreditNote", back_populates="customer")

class Warehouse(Base):
    __tablename__ = "warehouses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    contact_person = Column(String)
    email = Column(String)
    phone = Column(String)
    phone_work = Column(String, nullable=True)
    address = Column(String)
    city = Column(String)
    state = Column(String)
    country = Column(String)
    postal_code = Column(String)
    status = Column(String, default="Active")
    created_on = Column(DateTime, default=datetime.utcnow)

class ForecastRequest(BaseModel):
    product_id: int
    days_ahead: int = 7

class ForecastResponse(BaseModel):
    forecast: List[Dict[str, float]]  # e.g., [{'ds': '2025-11-03', 'yhat': 18.07, ...}]
    summary: str
