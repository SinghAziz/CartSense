const LIMITS: { title: string; body: string }[] = [
  {
    title: "Demand and inventory analytics",
    body: "Not in this phase. No stock or demand predictions are calculated.",
  },
  {
    title: "Offline event queue",
    body: "Not in this phase. A lost connection is reported, but events are not queued on the device and replayed.",
  },
  {
    title: "OCR",
    body: "Not in this phase. Identification uses barcodes and a generic detector only.",
  },
  {
    title: "Grocery SKU model",
    body: "Not in this phase. The detector recognises generic COCO classes; a barcode is the only SKU-level evidence.",
  },
  {
    title: "Multi-store fleet management",
    body: "Not in this phase. Stores, products and staff roles are managed; devices are not.",
  },
  {
    title: "Real payments and POS",
    body: "Not in this phase. The gateway is a fake adapter, no money moves, and no till is integrated.",
  },
  {
    title: "Discounts and coupons",
    body: "Not in this phase. The bill is the snapshotted line price plus tax.",
  },
];

/** Every stub gets a visible label, so a reviewer never mistakes it for a bug. */
export default function PhaseNotice() {
  return (
    <section className="card phase-notice">
      <h2>Not in this phase</h2>
      <ul>
        {LIMITS.map((limit) => (
          <li key={limit.title}>
            <strong>{limit.title}.</strong> {limit.body}
          </li>
        ))}
      </ul>
    </section>
  );
}
