"""Elegir precisión de cómputo nativa, sin confundir BF16 emulado con soporte."""


def inference_dtype(torch):
    return torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16
