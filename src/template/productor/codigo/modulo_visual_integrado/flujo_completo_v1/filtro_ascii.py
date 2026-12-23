"""Whitelist de tokens ASCII para metadatos de auditoria; no para piezas."""
def allowed_ascii_tokens(tokenizer_data):
    allowed={identifier for identifier,text,_ in tokenizer_data.regular_tokens if text.isascii()}
    eos=tokenizer_data.eos_token_id
    allowed.update(eos if isinstance(eos,list) else [eos])
    return allowed
def filter_allowed(tokens,whitelist):
    allowed=[token for token in tokens if token in whitelist]
    if not allowed:raise ValueError('No quedan tokens ASCII validos; detener sin aprobar.')
    return allowed
