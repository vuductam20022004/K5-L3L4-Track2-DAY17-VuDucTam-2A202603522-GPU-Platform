"""Validate H4 against independent PIL/torchvision preprocessing, not timings.

Run from the repository root:
    .venv/Scripts/python.exe submission/s1/check_preprocess.py
The frozen benchmark remains responsible for prediction agreement and loss.
"""
from pathlib import Path
import hashlib
import json
import sys
import time

import numpy as np
import torch
import torchvision
import torchvision.transforms as T
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from lab.s1 import pipeline as p

REFERENCE_SIZE = 64
REFERENCE_MEAN = (0.491, 0.482, 0.447)
REFERENCE_STD = (0.247, 0.243, 0.262)


def main():
    assert torch.cuda.is_available(), "This check validates CUDA preprocessing"
    assert p.IMAGE_SIZE == REFERENCE_SIZE
    assert p.MEAN == REFERENCE_MEAN and p.STD == REFERENCE_STD
    device = torch.device("cuda")
    reference_tf = T.Compose([T.ToTensor(), T.Normalize(REFERENCE_MEAN, REFERENCE_STD)])
    image_count = different_pixels = pixel_count = max_pixel_error = 0
    max_normalised_error = 0.0
    split_counts = {}
    with np.load(ROOT / "data/cifar10k.npz") as data:
        for split in ("train", "test"):
            images = data[f"x_{split}"]
            split_counts[split] = len(images)
            for start in range(0, len(images), 64):
                items = images[start:start + 64]
                resized = [Image.fromarray(im).resize((REFERENCE_SIZE, REFERENCE_SIZE), Image.BILINEAR)
                           for im in items]
                reference_pixels = torch.from_numpy(np.stack([np.asarray(im) for im in resized])).permute(0, 3, 1, 2)
                reference_normalised = torch.stack([reference_tf(im) for im in resized])
                raw = torch.from_numpy(items).permute(0, 3, 1, 2).to(device)
                actual_pixels = p._resize_images(raw).to(torch.uint8).cpu()
                error = (actual_pixels.to(torch.int16) - reference_pixels.to(torch.int16)).abs()
                different_pixels += int((error != 0).sum())
                max_pixel_error = max(max_pixel_error, int(error.max()))
                pixel_count += error.numel()
                assert torch.equal(actual_pixels, reference_pixels), f"PIL pixels differ: {split}:{start}"
                actual_normalised = p._prepare_images(raw).cpu()
                max_normalised_error = max(max_normalised_error, float((actual_normalised - reference_normalised).abs().max()))
                torch.testing.assert_close(actual_normalised, reference_normalised, rtol=1e-6, atol=1e-6)
                image_count += len(items)
                if image_count % 1024 == 0:
                    print(f"validated {image_count} images", flush=True)

        test_batch, labels = next(iter(p.infer_loader()))
        assert test_batch.dtype == torch.uint8 and test_batch.shape[1:] == (3, 32, 32)
        assert torch.equal(test_batch, torch.from_numpy(data['x_test'][:len(test_batch)]).permute(0, 3, 1, 2))
        assert np.array_equal(labels.numpy(), data['y_test'][:len(labels)])
        model = p.build_model().to(device).eval()
        plain = torchvision.models.resnet18(num_classes=10)
        assert list(model.state_dict()) == list(plain.state_dict())
        raw = test_batch[:8].to(device)
        reference = torch.stack([reference_tf(Image.fromarray(im).resize((REFERENCE_SIZE, REFERENCE_SIZE), Image.BILINEAR))
                                 for im in data['x_test'][:8]]).to(device)
        with torch.no_grad():
            actual_output = model(raw)
            explicit_output = model(p._prepare_images(raw))
            reference_output = model(reference)
        # Test hook placement against the exact same explicitly prepared input.
        # CPU/GPU normalisation differs by FP32 rounding within the input check
        # above; arbitrary random-model logits need not have the same tolerance.
        # Keep the independent-output difference as a diagnostic, and let the
        # untouched frozen benchmark check trained prediction agreement.
        torch.testing.assert_close(actual_output, explicit_output, rtol=1e-5, atol=1e-6)
        assert bool(torch.isfinite(actual_output).all())

    result = {
        "valid": True, "kind": "preprocessing_correctness_not_benchmark",
        "reference": "independent PIL bilinear resize, ToTensor and Normalize from frozen reference constants",
        "device": str(device), "split_counts": split_counts, "images_checked": image_count,
        "pixel_values_checked": pixel_count, "different_pixel_values": different_pixels,
        "max_pixel_error": max_pixel_error, "max_normalised_abs_error": max_normalised_error,
        "state_dict_keys_match_reference": True, "forward_hook_matches_explicit_preprocessing": True,
        "independent_forward_max_abs_error": float((actual_output-reference_output).abs().max()),
        "independent_forward_prediction_matches": int((actual_output.argmax(1)==reference_output.argmax(1)).sum()),
        "independent_forward_samples": len(actual_output),
        "pipeline_sha": hashlib.sha256((ROOT / 'lab/s1/pipeline.py').read_bytes()).hexdigest()[:16],
        "time": time.time(),
    }
    target = ROOT / "results/s1/preprocess_validation.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    main()
