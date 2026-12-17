"""SpecTTTra: spectro-temporal tokenizer and transformer (SONICS, MIT).

From sonics/layers/{embedding,tokenizer,transformer}.py and sonics/models/spectttra.py at commit
9156ffa; shortened and with timm's Mlp, DropPath and use_fused_attn written out
(music_rights_agent patch 1). Inference only: dropout and drop path are off.
"""

import math

import torch
import torch.nn as nn
import torch.nn.functional as F


class SinusoidPositionalEncoding(nn.Module):
    def __init__(self, token_dim, max_len=5000):
        super().__init__()
        pe = torch.zeros(max_len, token_dim)
        position = torch.arange(0, max_len, dtype=torch.float).unsqueeze(1)
        div_term = torch.exp(
            torch.arange(0, token_dim, 2).float() * (-torch.log(torch.tensor(10000.0)) / token_dim)
        )
        pe[:, 0::2] = torch.sin(position * div_term)
        pe[:, 1::2] = torch.cos(position * div_term)
        self.register_buffer("pe", pe.unsqueeze(0))

    def forward(self, x):
        return x + self.pe[:, : x.size(1), :]


class LearnedPositionalEncoding(nn.Module):
    def __init__(self, token_dim, num_tokens):
        super().__init__()
        self.pe = nn.Parameter(torch.randn(1, num_tokens, token_dim) * 0.02)

    def forward(self, x):
        return x + self.pe


class Tokenizer1D(nn.Module):
    """Temporal / spectral tokenizer: a strided 1-D convolution over clips of the spectrogram."""

    def __init__(self, input_dim, token_dim, clip_size, num_clips, pre_norm=False,
                 pe_learnable=False):
        super().__init__()
        self.conv1d = nn.Conv1d(input_dim, token_dim, clip_size, stride=clip_size,
                                bias=not pre_norm)
        self.act = nn.GELU()
        self.pos_encoder = (SinusoidPositionalEncoding(token_dim) if not pe_learnable
                            else LearnedPositionalEncoding(token_dim, num_clips))
        self.norm_pre = nn.LayerNorm(token_dim, eps=1e-6) if pre_norm else nn.Identity()

    def forward(self, x):
        x = self.act(self.conv1d(x)).transpose(1, 2)
        return self.norm_pre(self.pos_encoder(x))


class STTokenizer(nn.Module):
    def __init__(self, input_spec_dim, input_temp_dim, t_clip, f_clip, embed_dim, pre_norm=False,
                 pe_learnable=False):
        super().__init__()
        n_temporal = math.floor((input_temp_dim - t_clip) / t_clip + 1)
        n_spectral = math.floor((input_spec_dim - f_clip) / f_clip + 1)
        self.temporal_tokenizer = Tokenizer1D(input_spec_dim, embed_dim, clip_size=t_clip,
                                              num_clips=n_temporal, pre_norm=pre_norm,
                                              pe_learnable=pe_learnable)
        self.spectral_tokenizer = Tokenizer1D(input_temp_dim, embed_dim, clip_size=f_clip,
                                              num_clips=n_spectral, pre_norm=pre_norm,
                                              pe_learnable=pe_learnable)

    def forward(self, x):  # x: (B, F, T)
        temporal = self.temporal_tokenizer(x)
        spectral = self.spectral_tokenizer(x.permute(0, 2, 1))
        return torch.cat((temporal, spectral), dim=1)  # (B, T/t + F/f, dim)


class Mlp(nn.Module):  # music_rights_agent patch 1: timm.layers.Mlp, two linear layers and a GELU
    def __init__(self, in_features, hidden_features):
        super().__init__()
        self.fc1 = nn.Linear(in_features, hidden_features)
        self.act = nn.GELU()
        self.fc2 = nn.Linear(hidden_features, in_features)

    def forward(self, x):
        return self.fc2(self.act(self.fc1(x)))


class Attention(nn.Module):
    def __init__(self, dim, num_heads=8, qkv_bias=False):
        super().__init__()
        assert dim % num_heads == 0, "dim should be divisible by num_heads"
        self.num_heads = num_heads
        self.head_dim = dim // num_heads
        self.qkv = nn.Linear(dim, dim * 3, bias=qkv_bias)
        self.proj = nn.Linear(dim, dim)

    def forward(self, x):
        B, N, C = x.shape
        qkv = self.qkv(x).reshape(B, N, 3, self.num_heads, self.head_dim).permute(2, 0, 3, 1, 4)
        q, k, v = qkv.unbind(0)
        x = F.scaled_dot_product_attention(q, k, v)  # patch 1: timm's fused attention
        return self.proj(x.transpose(1, 2).reshape(B, N, C))


class TransformerBlock(nn.Module):
    def __init__(self, dim, num_heads, mlp_ratio=4.0, qkv_bias=False):
        super().__init__()
        self.norm1 = nn.LayerNorm(dim)
        self.attn = Attention(dim, num_heads=num_heads, qkv_bias=qkv_bias)
        self.norm2 = nn.LayerNorm(dim)
        self.mlp = Mlp(dim, int(dim * mlp_ratio))

    def forward(self, x):
        x = x + self.attn(self.norm1(x))
        return x + self.mlp(self.norm2(x))


class Transformer(nn.Module):
    def __init__(self, embed_dim, num_heads, num_layers, mlp_ratio=4.0, qkv_bias=False):
        super().__init__()
        self.blocks = nn.ModuleList([
            TransformerBlock(embed_dim, num_heads, mlp_ratio, qkv_bias) for _ in range(num_layers)
        ])

    def forward(self, x):
        for block in self.blocks:
            x = block(x)
        return x


class SpecTTTra(nn.Module):
    def __init__(self, input_spec_dim, input_temp_dim, embed_dim, t_clip, f_clip, num_heads,
                 num_layers, pre_norm=False, pe_learnable=False, mlp_ratio=4.0):
        super().__init__()
        self.embed_dim = embed_dim
        self.st_tokenizer = STTokenizer(input_spec_dim, input_temp_dim, t_clip, f_clip, embed_dim,
                                        pre_norm=pre_norm, pe_learnable=pe_learnable)
        self.transformer = Transformer(embed_dim, num_heads, num_layers, mlp_ratio=mlp_ratio)

    def forward(self, x):
        if x.dim() == 4:
            x = x.squeeze(1)
        return self.transformer(self.st_tokenizer(x))
