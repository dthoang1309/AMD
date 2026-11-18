"""Verify private image templates through the local APIs and queue."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import httpx,pymupdf
from PIL import Image,ImageDraw
from smoke_test import BASE_URL,wait

def main():
    image=Image.new('RGBA',(240,120))
    draw=ImageDraw.Draw(image);draw.rounded_rectangle((10,10,230,110),radius=20,fill='#5850c8')
    draw.text((65,50),'MY LOGO',fill='white')
    buffer=BytesIO();image.save(buffer,format='PNG');asset=buffer.getvalue()
    Path('artifacts/template-logo.png').write_bytes(asset)
    with httpx.Client(base_url=BASE_URL,headers={'Origin':BASE_URL},timeout=40) as c:
        c.get('/api/session').raise_for_status()
        sample=c.get('/api/sample');sample.raise_for_status()
        doc=c.post('/api/documents',files={'file':('sample.pdf',sample.content,'application/pdf')});doc.raise_for_status();doc=doc.json()
        logo=c.post('/api/documents',files={'file':('logo.png',asset,'image/png')});logo.raise_for_status();logo=logo.json()
        with httpx.Client(base_url=BASE_URL,headers={'Origin':BASE_URL},timeout=40) as stranger:
            stranger.get('/api/session')
            assert stranger.get(f"/api/documents/{logo['id']}/original").status_code==404
            other=stranger.post('/api/documents',files={'file':('sample.pdf',sample.content,'application/pdf')});other.raise_for_status()
            denied=stranger.post('/api/jobs',json={'document_id':other.json()['id'],'request_id':str(uuid4()),'settings':{'kind':'image','image_document_id':logo['id']}})
            assert denied.status_code==404,denied.text
        for kind in ('image','image_text'):
            body={'document_id':doc['id'],'request_id':str(uuid4()),'settings':{'kind':kind,'image_document_id':logo['id'],'layer':'under_content','text':'MY BRAND','image_width':180,'rotation':20,'opacity':.7}}
            r=c.post('/api/jobs',json=body);r.raise_for_status()
            duplicate=c.post('/api/jobs',json=body);duplicate.raise_for_status();assert duplicate.json()['id']==r.json()['id']
            job=wait(c,r.json()['id']);assert job['status']=='COMPLETED',job
            result=c.get(job['download_url']);result.raise_for_status()
            Path(f'artifacts/template-{kind}.pdf').write_bytes(result.content)
            with pymupdf.open(stream=result.content) as pdf:
                assert pdf[0].get_images()
                if kind=='image_text':assert 'MY BRAND' in pdf[0].get_text()
                pdf[0].get_pixmap().save(f'artifacts/template-{kind}.png')
            print('PASS',kind,'private ownership, idempotency, queued export and download',flush=True)
if __name__=='__main__':main()
