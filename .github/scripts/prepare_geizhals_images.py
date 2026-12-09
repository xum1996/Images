import concurrent.futures
import hashlib
import io
import json
from pathlib import Path
import time
from urllib.request import urlopen
from PIL import Image, ImageOps


def prepare(item, folder):
    key=item['key']
    assert len(key)==16 and all(c in '0123456789abcdef' for c in key)
    url=f'https://gzhls.at/pix/{key[:2]}/{key[2:4]}/{key}-n.webp'
    for attempt in range(3):
        try:
            with urlopen(url,timeout=40) as response:
                data=response.read(25000001)
            assert len(data)<=25000000
            assert hashlib.sha256(data).hexdigest()==item['source_sha256']
            break
        except Exception:
            if attempt==2: raise
            time.sleep(2+attempt)
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        image=ImageOps.exif_transpose(image).convert('RGBA')
        original_size=image.size
        flat=Image.new('RGB',image.size,'white')
        flat.paste(image,(0,0),image.getchannel('A'))
        resized=ImageOps.contain(flat,(1254,1254),Image.Resampling.LANCZOS)
        canvas=Image.new('RGB',(1254,1254),'white')
        offset=((1254-resized.width)//2,(1254-resized.height)//2)
        canvas.paste(resized,offset)
        target=folder/f'{key}_1254.jpg'
        canvas.save(target,'JPEG',quality=95,subsampling=0,optimize=True)
    with Image.open(target) as check:
        assert check.size==(1254,1254) and check.mode=='RGB'
        check.verify()
    saved=target.read_bytes()
    return {'key':key,'repository_path':target.as_posix(),'sha256':hashlib.sha256(saved).hexdigest(),
            'git_sha':hashlib.sha1(b'blob '+str(len(saved)).encode()+b'\0'+saved).hexdigest(),
            'size':[1254,1254],'source_size':original_size,'content_size':resized.size,'offset':offset,
            'source_sha256':item['source_sha256'],'matches_local_output':hashlib.sha256(saved).hexdigest()==item['output_sha256']}


for manifest_path in sorted(Path('geizhals/asus').glob('*/source_images.json')):
    folder=manifest_path.parent
    if (folder/'image_manifest.json').exists(): continue
    source=json.loads(manifest_path.read_text(encoding='utf-8'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results=list(pool.map(lambda item:prepare(item,folder),source['images']))
    assert len(results)==source['unique_image_count']
    (folder/'image_manifest.json').write_text(json.dumps({'images':results,'size':[1254,1254],
                    'mode':'contain_white_no_crop','count':len(results)},indent=2),encoding='utf-8')
    print(f'Prepared and verified {len(results)} images in {folder}',flush=True)
