# CartSense

CartSense turns a shopper's phone into the checkout for a physical shopping cart. It recognises products entering and leaving the cart, keeps a digital cart, and produces a verified bill. This glossary fixes the words we use for those things.

## Cart and billing

**Digital Cart**:
The authoritative set of **Cart Lines** for one **Shopping Session**. Only accepted **Cart Events** change it.
_Avoid_: basket, cart contents, cart state

**Cart Line**:
One **Product** and its quantity inside a **Digital Cart**, carrying the unit price that was in force when the line was created.
_Avoid_: item, row, entry

**Verified Bill**:
The total in paise for a **Digital Cart**, together with whether it is still provisional. A **Verified Bill** is not a **Payment**.
_Avoid_: total, receipt, invoice

**Transaction**:
A **Shopping Session** closed with a **Verified Bill** and a record of how that bill was verified.
_Avoid_: sale, order

**Payment**:
A movement of money attempted for a **Transaction** through an external payment provider. Independent of whether the **Verified Bill** is correct.
_Avoid_: checkout, charge, bill

**Price Record**:
The price of a **Product** from a stated moment onward, kept so that a past **Transaction** can still be reconstructed after the price changes.
_Avoid_: price, rate

## Catalogue

**Store**:
A single physical retail location, with its own products, prices and staff.
_Avoid_: branch, outlet, tenant

**Product**:
Something a **Store** sells, identified by its SKU code and barcode. A **Product** belongs to exactly one **Store**; the same physical item sold by two stores is two **Products**.
_Avoid_: SKU, item, article

## Shopping

**Shopping Session**:
One shopper's trip, on one **Device**, in one **Store**, from start to closure.
_Avoid_: trip, visit, cart session

**Device**:
The shopper's phone, as a client the system recognises. Not store hardware.
_Avoid_: terminal, cart unit, kiosk

## Perception

**Tracked Object**:
Something the camera has seen and followed over time within one **Shopping Session**. It may or may not correspond to a **Product**.
_Avoid_: item, instance, detection

**Cart Event**:
A claim that a **Product** was added to or removed from the cart at a point in time, together with the evidence for it. Only accepted **Cart Events** change the **Digital Cart**.
_Avoid_: scan, transfer, movement

**Exception**:
An open question about one **Cart Event** that a person must answer before that event can change the **Digital Cart**.
_Avoid_: error, flag, review item

**Detector Score**:
The model's raw confidence that the camera saw a given object. Uncalibrated; not the probability that the product was identified correctly.
_Avoid_: confidence, accuracy

**Identity Status**:
Whether a **Tracked Object** could be tied to a **Product**: resolved, unresolved, or contradictory.
_Avoid_: match, recognition

**Recognition Accuracy**:
The measured proportion of correct **Product** identifications over a defined test set. Unrelated to **Detector Score**.
_Avoid_: confidence, precision

## People

**Platform Admin**:
A staff member who can see every **Store**.

**Store Manager**:
A staff member responsible for one **Store**'s catalogue, prices and staff.

**Staff**:
A staff member of one **Store** who answers **Exceptions**.
