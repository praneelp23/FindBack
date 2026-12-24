"""Image preparation and ranking. Query uploads never go into the report database."""

from io import BytesIO
from pathlib import Path
from threading import Lock
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps, UnidentifiedImageError

Image.MAX_IMAGE_PIXELS = 24_000_000
cfg = ort.SessionOptions()
cfg.intra_op_num_threads = 2
cfg.inter_op_num_threads = 1
model = ort.InferenceSession(
    str(Path(__file__).parent / "models/dino.onnx"),
    cfg,
    providers=["CPUExecutionProvider"],
)
gate = Lock()


def encode(raw):
    with gate:
        try:
            with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
                if source.width * source.height > 24_000_000 or min(source.size) < 50:
                    raise ValueError
                source.thumbnail((1200, 1200))
                im = ImageOps.exif_transpose(source).convert("RGB")
        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
            SyntaxError,
        ):
            raise ValueError(
                "Choose a JPEG, PNG or WebP between 50 pixels per side and 24 megapixels."
            ) from None
        target = BytesIO()
        im.save(target, "JPEG", quality=87, optimize=True)
        # A full frame preserves the silhouette. A central crop reduces background clutter.
        views = [
            im.resize((224, 224), Image.Resampling.LANCZOS),
            ImageOps.fit(im, (224, 224)),
        ]
        x = np.asarray(views, dtype=np.float32) / 255
        x = (x - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        features = model.run(
            None, {"pixel_values": x.transpose(0, 3, 1, 2).astype("float32")}
        )[0][:, 0].mean(0)
        return target.getvalue(), (
            features / max(np.linalg.norm(features), 1e-8)
        ).astype("<f4").tobytes()


def similarity(a, b):
    return float(np.dot(np.frombuffer(a, "<f4"), np.frombuffer(b, "<f4")))
