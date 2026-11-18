"""Verify real local OCR, image protection, private masks and PDF downloads."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import httpx
import pymupdf
from PIL import Image, ImageDraw, ImageFont
from smoke_test import BASE_URL, wait


def main():
    artifacts = Path('artifacts')
    artifacts.mkdir(exist_ok=True)
    font = ImageFont.truetype('C:/Windows/Fonts/arial.ttf', 38)
    image = Image.new('RGB', (1200,800), 'white')
    draw = ImageDraw.Draw(image)
    lines = ['DOCUMENT TEXT PROTECTION', 'Keep the original text above the watermark.',
             'Watermark stays visible on the background.',
             'Nội dung tiếng Việt cần được giữ rõ ràng.',
             'Review every page before downloading.']
    for y, line in zip((160,260,360,460,560), lines):
        draw.text((80,y),line,font=font,fill='black')
    with httpx.Client(base_url=BASE_URL,headers={'Origin':BASE_URL},timeout=45) as client:
        client.get('/api/session').raise_for_status()
        def submit(document, operation, settings):
            body = dict(document_id=document['id'],request_id=str(uuid4()),operation=operation,settings=settings)
            response=client.post('/api/jobs',json=body);response.raise_for_status()
            assert client.post('/api/jobs',json=body).json()['id']==response.json()['id']
            return wait(client,response.json()['id'])
        for format in ('PNG','JPEG'):
            stream=BytesIO();image.save(stream,format=format)
            source=stream.getvalue()
            (artifacts / f'image-text-input.{format.lower()}').write_bytes(source)
            response=client.post('/api/documents',files={'file':(f'text.{format.lower()}',source)});response.raise_for_status()
            document=response.json()
            prep=submit(document,'prepare_image',{})
            assert prep['status']=='COMPLETED' and prep['text_mask_ready'],prep
            mask_url=f"/api/jobs/{prep['id']}/text-mask"
            mask=client.get(mask_url);mask.raise_for_status()
            with httpx.Client(base_url=BASE_URL) as stranger:
                stranger.get('/api/session')
                assert stranger.get(mask_url).status_code==404
            with Image.open(BytesIO(source)) as decoded, Image.open(BytesIO(mask.content)) as protected:
                before=decoded.convert('RGB').tobytes();pixels=protected.convert('RGBA').tobytes()
                ink=[i for i in range(len(before)//3) if max(before[i*3:i*3+3])<30]
                ratio=sum(pixels[i*4+3]==255 for i in ink)/len(ink)
                assert ratio > .98, (format,'detected dark ink coverage',ratio)
            job=submit(document,'add',dict(layer='protect_image',text='WATERMARK',font_size=120,opacity=1,color='#e02626',rotation=35))
            assert job['status']=='COMPLETED',job
            result=client.get(job['download_url']);result.raise_for_status()
            (artifacts / f'image-text-{format.lower()}-result.pdf').write_bytes(result.content)
            with pymupdf.open(stream=result.content) as pdf:
                pix=pdf[0].get_pixmap(matrix=pymupdf.Matrix(1200/pdf[0].rect.width,1200/pdf[0].rect.width))
                pix.save(str(artifacts/f'image-text-{format.lower()}-result.png'))
                output=pix.samples
                # Restored glyphs must stay dark even under a fully opaque watermark.
                assert sum(max(output[i*3:i*3+3])<45 for i in ink)/len(ink) > .98
                assert sum(output[i]>150 and output[i]-output[i+1]>80 for i in range(0,len(output),3))>1000
                assert 'WATERMARK' in pdf[0].get_text()
            print(f'PASS {format}: OCR dark-ink coverage {ratio:.2%}, protected output, private mask, idempotency and download')
        blank=BytesIO();Image.new('RGB',(500,400),'white').save(blank,format='PNG')
        response=client.post('/api/documents',files={'file':('blank.png',blank.getvalue())});response.raise_for_status()
        failed=submit(response.json(),'prepare_image',{})
        assert failed['status']=='FAILED' and 'No reliable' in failed['error'],failed
        print('PASS blank image: explicit detection failure')


if __name__=='__main__':
    main()
