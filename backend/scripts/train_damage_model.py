#!/usr/bin/env python3
"""
Trains the crop-damage model from labelled photos.

Put photos in one folder per class, using exactly the class names in
app/services/cv_service.py (Wheat_Healthy, Wheat_Submerged, ...):

    dataset/Wheat_Healthy/001.jpg
    dataset/Rice_Inundated/017.jpg

Then, from backend/:

    python scripts/train_damage_model.py dataset --out models/damage.pt

Set CV_WEIGHTS_PATH=models/damage.pt in .env and restart the API to turn the model on.
Look at the validation accuracy first: a weak model makes claim scores worse, not better.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader, Subset
from torchvision import transforms
from torchvision.datasets import ImageFolder
from torchvision.models import MobileNet_V3_Small_Weights

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.cv_service import CROP_DAMAGE_CLASSES, IMAGE_TRANSFORM, build_model  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Train the crop-damage model.")
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path, default=Path("models/damage.pt"))
    parser.add_argument("--epochs", type=int, default=10)
    args = parser.parse_args()

    augment = transforms.Compose([
        transforms.RandomHorizontalFlip(), transforms.ColorJitter(0.2, 0.2, 0.2), IMAGE_TRANSFORM,
    ])
    train_set, val_set = ImageFolder(args.dataset, augment), ImageFolder(args.dataset, IMAGE_TRANSFORM)
    if sorted(train_set.classes) != sorted(CROP_DAMAGE_CLASSES):
        wrong = sorted(set(train_set.classes) ^ set(CROP_DAMAGE_CLASSES))
        sys.exit(f"Folder names must match the model's classes. Missing or unknown: {wrong}")
    # Folders load alphabetically; the app uses the order in CROP_DAMAGE_CLASSES.
    to_app_index = torch.tensor([CROP_DAMAGE_CLASSES.index(name) for name in train_set.classes])

    torch.manual_seed(0)
    order = torch.randperm(len(train_set)).tolist()
    split = max(1, len(order) // 5)
    val = DataLoader(Subset(val_set, order[:split]), batch_size=32)
    train = DataLoader(Subset(train_set, order[split:]), batch_size=32, shuffle=True)

    model = build_model(MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    for parameter in model.features.parameters():
        parameter.requires_grad = False  # keep ImageNet features; small datasets overfit otherwise
    optimizer = torch.optim.Adam(model.classifier.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss()

    best = -1.0
    for epoch in range(1, args.epochs + 1):
        model.train()
        model.features.eval()
        for images, labels in train:
            optimizer.zero_grad()
            loss_fn(model(images), to_app_index[labels]).backward()
            optimizer.step()
        model.eval()
        with torch.no_grad():
            correct = sum((model(x).argmax(1) == to_app_index[y]).sum().item() for x, y in val)
        accuracy = correct / split
        print(f"epoch {epoch}: validation accuracy {accuracy:.1%} on {split} photos")
        if accuracy > best:
            best = accuracy
            args.out.parent.mkdir(parents=True, exist_ok=True)
            torch.save(model.state_dict(), args.out)
    print(f"Saved the best model ({best:.1%}) to {args.out}")


if __name__ == "__main__":
    main()
