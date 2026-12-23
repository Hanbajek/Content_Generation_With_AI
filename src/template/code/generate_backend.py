"""Recorded PixArt backend with adapter verification and VRAM measurements."""
import argparse,gc,inspect,json,runpy,sys,time
from pathlib import Path
import sys
sys.path.insert(0,'@@STUDY@@\\scripts')
from experiment_common import read,save

def token_kwargs(method,values):
    allowed=inspect.signature(method).parameters
    return {k:v for k,v in values.items() if k in allowed}

def embedding_call_kwargs(model,bundle,**values):
    result=dict(bundle,**values)
    if model in ('sana','pixart'):result['negative_prompt']=None
    return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--backend-config',type=Path,required=True)
    parser.add_argument('--output-dir',type=Path,required=True);parser.add_argument('--prompt-file',type=Path,required=True)
    parser.add_argument('--generate-from');parser.add_argument('--inference-steps',type=int);parser.add_argument('--guidance-scale',type=float)
    parser.add_argument('--model');parser.add_argument('--vae');parser.add_argument('--vae-variant');parser.add_argument('--lora-scale',type=float)
    args=parser.parse_args();cfg=read(args.backend_config)
    if cfg['model']!='pixart':raise ValueError('This release supports only the recorded PixArt pipeline')
    import torch
    if not torch.cuda.is_available():raise RuntimeError('Se requiere CUDA para el piloto local.')
    torch.cuda.reset_peak_memory_stats();begin=time.monotonic();measurements=[]
    try:
        import diffusers,transformers
        model=Path(cfg['local_path']);index=read(model/'model_index.json');pipeline_cls=getattr(diffusers,index['_class_name'])
        variant='fp16' if any((model/'transformer').glob('*.fp16.safetensors')) else None
        text_variant='fp16' if any((model/'text_encoder').glob('*.fp16*.safetensors')) else None
        from transformers import BitsAndBytesConfig
        text_dtype=torch.float32 if cfg.get('text_encoder_compute_dtype')=='float32' else torch.float16
        quant=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=text_dtype)
        encoder_cls=getattr(transformers,index['text_encoder'][1])
        encoder=encoder_cls.from_pretrained(str(model/'text_encoder'),torch_dtype=text_dtype,quantization_config=quant,
            device_map={'':0},local_files_only=True,**({'variant':text_variant} if text_variant else {}))
        encode_pipe=pipeline_cls.from_pretrained(str(model),text_encoder=encoder,transformer=None,vae=None,torch_dtype=torch.float16,local_files_only=True,**({'variant':variant} if variant else {}))
        requests=[json.loads(line) for line in args.prompt_file.read_text('utf-8').splitlines() if line.strip()]
        encoded=[]
        for request in requests:
            values=dict(prompt=request['prompt']+' One continuous unified environment, never separate photos, collage or vignettes. No writing or logos.',negative_prompt=request.get('negative_prompt',''),device=torch.device('cuda'),num_images_per_prompt=1,do_classifier_free_guidance=cfg['guidance']>1)
            with torch.inference_mode():embeds=encode_pipe.encode_prompt(**token_kwargs(encode_pipe.encode_prompt,values))
            if cfg['model'] in ('sana','pixart'):
                names=('prompt_embeds','prompt_attention_mask','negative_prompt_embeds','negative_prompt_attention_mask')
                bundle={k:v.detach().cpu() for k,v in zip(names,embeds) if v is not None}
            else:
                positive=embeds[0] if isinstance(embeds,tuple) else embeds
                bundle=dict(prompt_embeds=positive.detach().cpu())
                if cfg['model']=='qwen_image' and len(embeds)>1 and embeds[1] is not None:bundle['prompt_embeds_mask']=embeds[1].detach().cpu()
                if cfg['guidance']>1 and 'negative_prompt_embeds' in inspect.signature(pipeline_cls.__call__).parameters:
                    values['prompt']=request.get('negative_prompt','')
                    with torch.inference_mode():negative=encode_pipe.encode_prompt(**token_kwargs(encode_pipe.encode_prompt,values))
                    negative=negative[0] if isinstance(negative,tuple) else negative
                    bundle['negative_prompt_embeds']=negative.detach().cpu()
            encoded.append(bundle)
        save(args.output_dir/'text_encoding.json',dict(prompt_translation='shared_prompt_plus_unified_constraint',quantization='NF4 encoder only during encoding',shapes=[{k:list(v.shape) for k,v in bundle.items()} for bundle in encoded]))
        del encode_pipe,encoder,embeds;gc.collect();torch.cuda.empty_cache()
        kwargs=dict(text_encoder=None,torch_dtype=torch.float16,local_files_only=True)
        if variant:kwargs['variant']=variant
        if cfg['model'] in ('flux','qwen_image'):
            from diffusers import BitsAndBytesConfig as DiffusionQuant
            transformer_cls=getattr(diffusers,index['transformer'][1])
            transformer=transformer_cls.from_pretrained(str(model/'transformer'),quantization_config=DiffusionQuant(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_compute_dtype=torch.float16),torch_dtype=torch.float16,device_map={'':0},local_files_only=True)
            kwargs['transformer']=transformer
        pipe=pipeline_cls.from_pretrained(str(model),**kwargs)
        if cfg['model']=='pixart' and cfg.get('adapter'):
            from peft import PeftModel
            wrapped=PeftModel.from_pretrained(pipe.transformer,cfg['adapter'],is_trainable=False)
            pipe.transformer=wrapped.merge_and_unload(safe_merge=True)
            del wrapped
            save(args.output_dir/'adapter_load_check.json',dict(success=True,format='PEFT',checkpoint=cfg['adapter'],scale=1.0,method='safe_merge'))
        if cfg['model'] in ('flux','qwen_image'):pipe.to('cuda')
        else:pipe.enable_model_cpu_offload()
        if hasattr(pipe.vae,'enable_tiling'):pipe.vae.enable_tiling()
        dest=args.output_dir/'generated';dest.mkdir(parents=True,exist_ok=True)
        if any(dest.glob('*.png')):raise FileExistsError('No sobrescribir imágenes existentes.')
        actual=[]
        for number,(request,bundle) in enumerate(zip(requests,encoded),1):
            seed=request['seed'];bundle={k:v.to('cuda',dtype=torch.float16 if v.is_floating_point() else v.dtype) for k,v in bundle.items()}
            if any(v.is_floating_point() and not torch.isfinite(v).all() for v in bundle.values()):raise ValueError('non_finite_prompt_embeddings: revisar precisión/quantización; no es una puntuación de calidad visual.')
            torch.cuda.synchronize();start=time.monotonic()
            call_values=embedding_call_kwargs(cfg['model'],bundle,width=request['width'],height=request['height'],num_inference_steps=cfg['steps'],generator=torch.Generator('cpu').manual_seed(seed))
            # SANA/PixArt default negative_prompt to an empty STRING, which
            # conflicts with an already encoded negative embedding.
            guidance_key='guidance_scale' if 'guidance_scale' in inspect.signature(pipe.__call__).parameters else 'true_cfg_scale'
            call_values[guidance_key]=cfg['guidance']
            with torch.inference_mode():image=pipe(**token_kwargs(pipe.__call__,call_values)).images[0]
            torch.cuda.synchronize();measurements.append(dict(inference_seconds=time.monotonic()-start,seed=seed))
            path=dest/f'{number:03d}_seed{seed}.png';image.convert('RGB').save(path);actual.append(dict(request,actual_image_size=list(image.size)))
        save(dest/'generation_config.json',dict(model=cfg['repo_id'],revision=cfg['revision'],checkpoint=cfg['adapter'],inference_steps=cfg['steps'],guidance_scale=cfg['guidance'],guidance_parameter=guidance_key,negative_conditioning_applied=cfg['guidance']>1,requests=actual,quantization=cfg['quantization'],text_encoder_compute_dtype=str(text_dtype),scheduler_class=pipe.scheduler.__class__.__name__,scheduler_config=dict(pipe.scheduler.config),condition=cfg['condition']))
    finally:
        save(args.output_dir/'resource_measurements.json',dict(total_seconds=time.monotonic()-begin,peak_allocated_bytes=torch.cuda.max_memory_allocated(),peak_reserved_bytes=torch.cuda.max_memory_reserved(),gpu=torch.cuda.get_device_name(),capability=list(torch.cuda.get_device_capability()),measurements=measurements,backend=cfg))

if __name__=='__main__':main()
