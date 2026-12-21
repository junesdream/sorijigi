# From https://github.com/raraz15/Discogs-VINet @ 7975d06 (MIT, Copyright (c) 2024 Recep Oğuz
# Araz): model/nets/cqtnet.py, model/nets/aux.py (Linear) and utilities/tensor_op.py
# (l2_normalize). Only the options of the MIREX checkpoint are kept.
import torch
import torch.nn as nn


def l2_normalize(x: torch.Tensor, eps: float = 1e-12) -> torch.Tensor:
    norms = torch.norm(x, p=2, dim=1, keepdim=True)
    norms = norms + ((norms == 0).type_as(norms) * eps)  # precision="high" of upstream
    return x / norms


class Linear(torch.nn.Module):
    def __init__(self, nin, nout, dim=-1, bias=True):
        super().__init__()
        self.lin = torch.nn.Linear(nin, nout, bias=bias)
        self.dim = dim

    def forward(self, h):
        if self.dim != -1:
            h = h.transpose(self.dim, -1)
        h = self.lin(h)
        if self.dim != -1:
            h = h.transpose(self.dim, -1)
        return h


class CQTNet(nn.Module):
    # music_rights_agent patch: norm "bn", pool "adaptive_max" and projection "linear" are fixed
    # (the checkpoint's config); upstream chooses them by string.
    def __init__(self, ch_in: int = 40, ch_out: int = 512, l2_normalize: bool = True):
        super().__init__()
        norm = nn.BatchNorm2d
        self.l2_normalize = l2_normalize
        self.front_end = nn.Sequential(
            nn.Conv2d(1, ch_in, kernel_size=(12, 3), dilation=(1, 1), padding=(6, 0), bias=False),
            norm(ch_in),
            nn.ReLU(inplace=True),
            nn.Conv2d(ch_in, 2 * ch_in, kernel_size=(13, 3), dilation=(1, 2), bias=False),
            norm(2 * ch_in),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((1, 2), stride=(1, 2), padding=(0, 1)),
            nn.Conv2d(2 * ch_in, 2 * ch_in, kernel_size=(13, 3), dilation=(1, 1), bias=False),
            norm(2 * ch_in),
            nn.ReLU(inplace=True),
            nn.Conv2d(2 * ch_in, 2 * ch_in, kernel_size=(3, 3), dilation=(1, 2), bias=False),
            norm(2 * ch_in),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((1, 2), stride=(1, 2), padding=(0, 1)),
            nn.Conv2d(2 * ch_in, 4 * ch_in, kernel_size=(3, 3), dilation=(1, 1), bias=False),
            norm(4 * ch_in),
            nn.ReLU(inplace=True),
            nn.Conv2d(4 * ch_in, 4 * ch_in, kernel_size=(3, 3), dilation=(1, 2), bias=False),
            norm(4 * ch_in),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((1, 2), stride=(1, 2), padding=(0, 1)),
            nn.Conv2d(4 * ch_in, 8 * ch_in, kernel_size=(3, 3), dilation=(1, 1), bias=False),
            norm(8 * ch_in),
            nn.ReLU(inplace=True),
            nn.Conv2d(8 * ch_in, 8 * ch_in, kernel_size=(3, 3), dilation=(1, 2), bias=False),
            norm(8 * ch_in),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((1, 2), stride=(1, 2), padding=(0, 1)),
            nn.Conv2d(8 * ch_in, 16 * ch_in, kernel_size=(3, 3), dilation=(1, 1), bias=False),
            nn.BatchNorm2d(16 * ch_in),
            nn.ReLU(inplace=True),
            nn.Conv2d(16 * ch_in, 16 * ch_in, kernel_size=(3, 3), dilation=(1, 2), bias=False),
            nn.BatchNorm2d(16 * ch_in),
            nn.ReLU(inplace=True),
        )
        self.pool = nn.AdaptiveMaxPool2d((1, 1))
        self.proj = Linear(16 * ch_in, ch_out, bias=False)

    def forward(self, x):
        x = self.front_end(x)
        x = self.pool(x)
        x = torch.flatten(x, 1)
        x = self.proj(x)
        if self.l2_normalize:
            x = l2_normalize(x)
        return x
