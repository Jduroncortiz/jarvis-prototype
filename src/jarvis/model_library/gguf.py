"""Bounded metadata inspection, not tensor loading or execution of remote Jinja."""
import hashlib
import io
import struct

from jarvis.models.profiles import ModelProfile, PROFILE_PATH
import json


def inspect(path, entry, check=lambda:None):
    # At most 16 MiB, 512 keys and 500k array elements. No model-sized arrays.
    with path.open('rb') as source:
        data=io.BytesIO(source.read(16*1024*1024))
    def take(size):
        if size<0 or size>16*1024*1024:raise ValueError('gguf_metadata_limit')
        value=data.read(size)
        if len(value)!=size:raise ValueError('gguf_metadata_limit')
        return value
    def number(code):return struct.unpack('<'+code,take(struct.calcsize('<'+code)))[0]
    def string(keep=True):
        size=number('Q')
        if size>1024*1024:raise ValueError('gguf_string_limit')
        raw=take(size)
        return raw.decode('utf-8') if keep else None
    scalar={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}
    def value(kind,keep=False):
        check()
        if kind==8:return string(keep)
        if kind in scalar:return number(scalar[kind])
        if kind==9:
            subtype,count=number('I'),number('Q')
            if subtype not in {*scalar,8} or count>500000:raise ValueError('gguf_array_limit')
            if subtype in scalar:
                take(count*struct.calcsize('<'+scalar[subtype]));return None
            for _ in range(count):value(subtype)
            return None
        raise ValueError('gguf_type')
    if take(4)!=b'GGUF' or number('I')!=3:raise ValueError('gguf_version')
    tensors,fields=number('Q'),number('Q')
    if not 1<=tensors<=5000 or not 1<=fields<=512:raise ValueError('gguf_count')
    wanted={'general.architecture','general.file_type','tokenizer.chat_template','qwen2.context_length','qwen35.context_length'}
    metadata={}
    for _ in range(fields):
        key=string(); kind=number('I')
        result=value(kind,key in wanted)
        if key in metadata:raise ValueError('gguf_duplicate_key')
        if key in wanted:metadata[key]=result
    architecture=metadata.get('general.architecture')
    template=metadata.get('tokenizer.chat_template')
    if architecture not in ('qwen2','qwen35') or not isinstance(template,str):raise ValueError('gguf_architecture_or_template')
    digest=hashlib.sha256(template.encode('utf-8')).hexdigest()
    vetted=json.loads(PROFILE_PATH.read_text(encoding='utf-8'))['profiles']
    if not any(p['architecture']==architecture and p['template_sha256']==digest for p in vetted):
        raise ValueError('gguf_template_unsupported')
    if metadata.get('general.file_type')!=15:raise ValueError('gguf_quantization_unsupported')
    context=metadata.get(architecture+'.context_length')
    if type(context) is not int or context<2048:raise ValueError('gguf_context_unsupported')
    profile=ModelProfile.parse({'id':entry['id'],'display_name':entry['name'],'repository':entry['repository'],
        'revision':entry['revision'],'model_file':entry['filename'],'model_bytes':entry['size'],'model_sha256':entry['sha256'],
        'architecture':architecture,'template_sha256':digest,'reasoning_mode':'direct' if architecture=='qwen35' else 'none',
        'context_tokens':2048,'output_tokens':128,'reserve_tokens':16 if architecture=='qwen35' else 0,
        'sampling':{'temperature':0,'seed':42,'top_p':1,'top_k':40,'min_p':0},
        'deployment_memory_mib':entry['estimated_memory_mib']})
    return profile
