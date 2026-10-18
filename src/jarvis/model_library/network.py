"""HF-only binary transfer using the existing pinned TLS/deadline primitives."""
from http.client import HTTPException
import json
import re
import time
from urllib.parse import urljoin, urlsplit

from jarvis.tools.web import NetworkDeadline, PinnedConnection, resolve_public, WebError
from jarvis.tools.execution import Cancellation

HOSTS = {'huggingface.co', 'cdn-lfs.huggingface.co', 'cdn-lfs.hf.co',
         'cdn-lfs-us-1.hf.co', 'cas-bridge.xethub.hf.co', 'us.aws.cdn.hf.co'}


def destination(url):
    if not isinstance(url,str) or len(url)>8192 or any(ord(c)<33 or ord(c)>126 for c in url) or '\\' in url:
        raise WebError('download_destination')
    try:
        parts=urlsplit(url)
        if (parts.scheme!='https' or parts.hostname not in HOSTS or parts.port not in (None,443)
                or parts.username is not None or parts.password is not None or parts.fragment):
            raise ValueError()
    except ValueError:
        raise WebError('download_destination') from None
    return parts


class HuggingFace:
    def transfer(self, url, output, maximum, deadline, cancel, progress=lambda size:None, exact=None):
        guard=NetworkDeadline(deadline)
        connection=response=None
        cancel.add(guard)
        try:
            guard.start()
            for _ in range(4):
                cancel.check(); parts=destination(url)
                addresses=resolve_public(parts.hostname,deadline,cancel)
                connection=PinnedConnection(parts.hostname,addresses[0],443,guard.remaining(),True)
                connection.deadline_guard=guard
                path=parts.path or '/'
                if parts.query:path+='?'+parts.query
                connection.request('GET',path,headers={'Accept':'application/octet-stream, application/json','Accept-Encoding':'identity'})
                response=connection.getresponse(); guard.remaining()
                if response.status in (301,302,303,307,308):
                    location=response.getheader('Location')
                    if not location:raise WebError('download_redirect')
                    url=urljoin(url,location); destination(url)
                    response.close(); connection.close(); response=connection=None
                    continue
                if response.status!=200:raise WebError('download_http_'+str(response.status))
                if response.getheader('Content-Encoding','identity')!='identity':raise WebError('download_encoding')
                lengths=response.headers.get_all('Content-Length',[])
                if lengths:
                    if len(lengths)!=1 or not re.fullmatch(r'[0-9]{1,12}',lengths[0]):raise WebError('download_length')
                    length=int(lengths[0])
                    if length>maximum or (exact is not None and length!=exact):raise WebError('download_length')
                size=0
                while True:
                    cancel.check(); guard.remaining()
                    block=response.read1(1024*1024)
                    guard.remaining(); cancel.check()
                    if not block:break
                    size+=len(block)
                    if size>maximum:raise WebError('download_size')
                    output.write(block); progress(size)
                if exact is not None and size!=exact:raise WebError('download_incomplete')
                return size
            raise WebError('download_redirect_limit')
        finally:
            cancel.remove(guard); guard.close()
            if response:response.close()
            if connection:connection.close()

    def metadata(self, repository, revision, filename, cancel):
        import io
        output=io.BytesIO()
        self.transfer(f'https://huggingface.co/api/models/{repository}/revision/{revision}?blobs=true',
                      output,1024*1024,time.monotonic()+15,cancel)
        document=json.loads(output.getvalue().decode('utf-8'))
        if document.get('sha')!=revision or document.get('id','').casefold()!=repository.casefold():
            raise WebError('revision_mismatch')
        candidates=[f for f in document.get('siblings',[]) if f.get('rfilename')==filename]
        if len(candidates)!=1:raise WebError('model_file_not_found')
        item=candidates[0]; size=item.get('size'); digest=item.get('lfs',{}).get('sha256')
        if type(size) is not int or not 1024<=size<=6*1024**3 or not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):
            raise WebError('model_metadata')
        license=document.get('cardData',{}).get('license','unknown')
        if not isinstance(license,str) or len(license)>120:license='See pinned model card'
        return {'size':size,'sha256':digest,'license':license}
