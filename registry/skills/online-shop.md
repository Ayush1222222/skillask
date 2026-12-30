---
id: online-shop
name: Online Shop
description: Build an online shop or marketplace with products, variants, stock, cart, checkout, payments, orders and returns. Use when making an e-commerce website, a web store, or adding buying to a site.
kind: skill
triggers_positive:
  - build an e-commerce website
  - make an online shop with a cart
  - I want to sell my products online
  - add checkout and payments to my shop
  - create a marketplace for sellers
  - the shop sells more than we have in stock
  - sell clothes from my brand online
triggers_negative:
  - Do NOT route here if the site only presents a business and sells nothing.
  - Do NOT route here if the request is about an existing Shopify or WooCommerce theme.
  - Do NOT route here if the task is counting warehouse stock without customers who order.
file_signals: []
verification_rules:
  - id: float-money
    type: regex
    flags: i
    pattern: |-
      \b(?:price|total|amount|subtotal)\w*\s*(?:=|:)\s*(?:parseFloat|float)\(
    files: ["*.py", "*.js", "*.ts", "*.tsx"]
    message: Money as a floating point number loses cents. Store whole cents, or use a decimal type.
    severity: error
    bad_example: 'total = float(row["total"])'
    good_example: 'total_cents = int(row["total_cents"])'
  - id: price-from-client
    type: regex
    flags: i
    pattern: |-
      \breq(?:uest)?\.(?:body|json|form)\b[^\n]{0,20}\b(?:price|total|amount)\b
    files: ["*.py", "*.js", "*.ts"]
    message: A price sent by the browser can be changed by the buyer. Look prices up on the server.
    severity: error
    bad_example: 'const total = req.body.total'
    good_example: 'const total = priceOf(await loadCart(req.session.cartId))'
---
# Online Shop

The shop must never sell what isn't there, charge the wrong amount or lose an order. Get that right first, then make it beautiful.

## Data
- `product` has `variants` (size, colour). Price and stock belong to the variant, also when there is only one.
- Store money as whole cents with a currency. Never use floating point.
- An order copies name, variant, unit price, tax and shipping at the moment of purchase. Later price changes must not alter old orders.
- An order moves through named states: `pending`, `paid`, `packed`, `shipped`, `delivered`, `cancelled`, `refunded`. Only allow the steps that make sense, and keep when and by whom.

## Stock
Take stock in one database step that can fail: `UPDATE variant SET stock = stock - :n WHERE id = :id AND stock >= :n`, then check that one row changed. Reading first and writing later sells the last piece twice. If the cart holds stock, give the hold an end time and release it.

## Checkout
1. The server recalculates everything from its own prices. The browser sends only variant ids and quantities.
2. Create the order as `pending` with a unique key, so that a double click or a reload gives the same order.
3. Use the payment provider's hosted page or fields. Never touch card numbers. Build against its test mode, and leave the keys to the owner.
4. Mark the order as paid only from the provider's signed webhook, not from the "thank you" page. The webhook can arrive twice or late: handle each event once.
5. Payment failed or abandoned: release the stock and keep the cart.

Without online payment, build the same path with "pay on delivery" or "bank transfer" as the method.

## Pages
Home, category with filters and sorting, product, cart, checkout, order confirmation, order status by link, and an admin page for products, stock and orders. Guests can buy unless told otherwise. Show the full price with shipping before the last step. Design for a phone first: a large picture, a clear price, one obvious button, and useful empty, sold out and error states. Take the look from the brand and the products, not from a template.

## Check it
- Two buyers order the last piece at once: exactly one succeeds.
- The same webhook arrives twice: one paid order, one email.
- A changed price or quantity below one in the request is refused.
- A refund brings the stock back once.
- The whole path from product to confirmation works with a keyboard and on a narrow screen.

Don't invent reviews, discounts, legal texts or stock numbers. Use clearly marked sample products, and list what the owner must supply: legal pages, tax rates, shipping prices, payment account.
