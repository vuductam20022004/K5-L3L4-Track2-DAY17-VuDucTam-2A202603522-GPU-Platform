"""Section 1 · the pipeline you optimise.

This file trains ResNet-18 for one epoch on 10k parcel-sized images and then
serves batched predictions. It is correct, and it is slow ON PURPOSE in
several places. Do not guess which: profile first (`python run.py s1 profile`),
name the bottleneck, change ONE thing, re-measure (`python run.py s1 bench --tag ...`).

Contract with the frozen benchmark (lab/s1/bench.py) — keep these names:
    build_model() -> nn.Module
    make_optimizer(model) -> torch.optim.Optimizer
    train_loader() / infer_loader() -> iterable of (x, y)   x: uint8 or float, any layout
    train_one_epoch(model, opt, loader, device) -> list[float]  (per-step losses)
    prepare_for_inference(model, device) -> nn.Module
    infer_step(model, x_on_device) -> logits   (x already moved by the bench)
"""
from __future__ import annotations

import numpy as np
import torch
import torch.nn.functional as F
import torchvision

from lab.common import DATA

IMAGE_SIZE = 64          # the camera crop size used at the sorting station
BATCH_SIZE = 16
INFER_BATCH = 64
NUM_WORKERS = 0
MEAN, STD = (0.491, 0.482, 0.447), (0.247, 0.243, 0.262)


class ParcelImages(torch.utils.data.Dataset):
    def __init__(self, split: str):
        d = np.load(DATA / "cifar10k.npz")
        self.x, self.y = d[f"x_{split}"], d[f"y_{split}"]

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        return torch.from_numpy(self.x[i]).permute(2, 0, 1), int(self.y[i])


def _resize_images(x):
    """Batched equivalent of the baseline RGB PIL bilinear resize.

    Pillow quantises to 8-bit after each separable pass. Preserve that rounding
    so changing preprocessing location does not change the intended pixels.
    """
    x = x.to(dtype=torch.float32)
    height, width = x.shape[-2:]
    if width != IMAGE_SIZE:
        x = F.interpolate(x, size=(height, IMAGE_SIZE), mode="bilinear",
                          align_corners=False, antialias=True)
        x = torch.floor(x + 0.5).clamp_(0, 255)
    if height != IMAGE_SIZE:
        x = F.interpolate(x, size=(IMAGE_SIZE, IMAGE_SIZE), mode="bilinear",
                          align_corners=False, antialias=True)
        x = torch.floor(x + 0.5).clamp_(0, 255)
    return x


def _prepare_images(x):
    if x.dtype != torch.uint8:
        return x
    x = _resize_images(x).div_(255.0)
    mean = x.new_tensor(MEAN).view(1, 3, 1, 1)
    std = x.new_tensor(STD).view(1, 3, 1, 1)
    return x.sub_(mean).div_(std)


def _preprocess_model_input(_model, inputs):
    return (_prepare_images(inputs[0]), *inputs[1:])


def build_model() -> torch.nn.Module:
    model = torchvision.models.resnet18(num_classes=10)
    # A hook keeps state_dict keys identical to the frozen ResNet reference and
    # applies the same preprocessing in training, inference and profiling.
    model.register_forward_pre_hook(_preprocess_model_input)
    return model


def make_optimizer(model):
    return torch.optim.SGD(model.parameters(), lr=0.05, momentum=0.9, weight_decay=5e-4)


def train_loader():
    return torch.utils.data.DataLoader(ParcelImages("train"), batch_size=BATCH_SIZE,
                                       shuffle=True, num_workers=NUM_WORKERS)


def infer_loader():
    return torch.utils.data.DataLoader(ParcelImages("test"), batch_size=INFER_BATCH,
                                       shuffle=False, num_workers=NUM_WORKERS)


def train_one_epoch(model, opt, loader, device) -> list[float]:
    model.train()
    losses = []
    for step, (x, y) in enumerate(loader):
        x, y = x.to(device), y.to(device)
        loss = F.cross_entropy(model(x), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
        # Keep detached scalars on-device instead of synchronising every step.
        losses.append(loss.detach())
        if step % 100 == 0:
            recent_loss = torch.stack(losses[-100:]).mean().item()
            print(f"  step {step:4d}  loss {recent_loss:.3f}")
    # The benchmark times this transfer too; preserve one float per train step.
    return torch.stack(losses).cpu().tolist() if losses else []


def prepare_for_inference(model, device):
    return model.to(device).eval()


@torch.no_grad()
def infer_step(model, x):
    return model(x)
