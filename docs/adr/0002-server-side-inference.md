# Inference runs on the server, not on the phone

The patent describes edge inference on the shopper's phone, but the working pipeline is Python (YOLOX ONNX → ByteTrack → barcode association → identification → event engine), and the delivery window is six weeks. We therefore have the browser send frames to Django, which runs the existing pipeline and returns cart state. The patent's own Expansion section permits splitting compute between phone and server, so this does not weaken the novelty claim; only the producer of observations changes if inference later moves to the edge.

## Consequences

- A **Shopping Session**'s pipeline state is bound to the Django process (see ADR-0005).
- The phone is a camera and nothing more in this phase; capture cost is JPEG frames over the local network at 2–3 fps.
- The ML code must stay importable as a library with no Django dependency, so the move to the edge is a swap of one producer.
