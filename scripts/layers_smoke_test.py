"""Check intact watermark layers through local APIs and workers."""
from pathlib import Path
from uuid import uuid4
from io import BytesIO
import httpx
import pymupdf
from PIL import Image
from smoke_test import BASE_URL, wait


def main():
    artifacts=Path('artifacts');artifacts.mkdir(exist_ok=True)
    with pymupdf.open() as document:
        page=document.new_page(width=600,height=400)
        page.draw_rect(page.rect,fill=(.97,.98,1),color=None)
        page.insert_text((40,65),'Intact watermark layers',fontsize=25)
        page.draw_rect((100,140,500,240),fill=(.05,.1,.2),color=None)
        page.insert_text((120,185),'TEXT AND FIGURE STAY ABOVE',fontsize=17,color=(1,1,1))
        page.draw_rect((50,270,180,350),fill=(1,1,1),color=(0,0,0))
        page.insert_text((62,310),'Framed figure',fontsize=12)
        source=document.tobytes()
        png=page.get_pixmap(matrix=pymupdf.Matrix(2,2)).tobytes('png')
        jpeg=page.get_pixmap(matrix=pymupdf.Matrix(2,2)).tobytes('jpeg')
    with httpx.Client(base_url=BASE_URL,headers={'Origin':BASE_URL},timeout=45) as client:
        client.get('/api/session').raise_for_status()
        def submit(doc,operation,settings):
            body=dict(document_id=doc['id'],request_id=str(uuid4()),operation=operation,settings=settings)
            response=client.post('/api/jobs',json=body);response.raise_for_status()
            assert client.post('/api/jobs',json=body).json()['id']==response.json()['id']
            result=wait(client,response.json()['id']);assert result['status']=='COMPLETED',result
            return result
        for extension,data in [('pdf',source),('png',png),('jpg',jpeg)]:
            (artifacts/f'layers-input.{extension}').write_bytes(data)
            response=client.post('/api/documents',files={'file':(f'background.{extension}',data)});response.raise_for_status()
            doc=response.json()
            prep=submit(doc,'prepare_layers' if extension=='pdf' else 'prepare_image_layers',{'page':1} if extension=='pdf' else {})
            # The navy box and the framed box each hold text, so both are panels.
            assert prep['layout']['counts']['panel']==2 and prep['layout']['counts']['text']>=1,prep['layout']['counts']
            assert all(0<=r['x0']<r['x1']<=1 and 0<=r['y0']<r['y1']<=1 for r in prep['layout']['regions'])
            mask_response=client.get(f"/api/jobs/{prep['id']}/text-mask");mask_response.raise_for_status()
            with Image.open(BytesIO(mask_response.content)) as mask:
                assert mask.getpixel((int(mask.width*.5),int(mask.height*.48)))[3]==255
                assert mask.getpixel((int(mask.width*.5),int(mask.height*.25)))[3]==0
            with httpx.Client(base_url=BASE_URL) as stranger:
                stranger.get('/api/session')
                assert stranger.get(f"/api/jobs/{prep['id']}/text-mask").status_code==404
            job=submit(doc,'add',dict(layer='under_content' if extension=='pdf' else 'under_image',text='WATERMARK',font_size=120,color='#e02626',opacity=1,rotation=35))
            result=client.get(job['download_url']);result.raise_for_status()
            (artifacts/f'layers-{extension}-result.pdf').write_bytes(result.content)
            with pymupdf.open(stream=result.content) as output:
                assert 'WATERMARK' in output[0].get_text(), 'Watermark must remain whole native text'
                pix=output[0].get_pixmap(matrix=pymupdf.Matrix(2,2))
                pix.save(str(artifacts/f'layers-{extension}-result.png'))
                # The navy figure remains navy; red watermark pixels exist elsewhere.
                rgb=Image.frombytes('RGB',(pix.width,pix.height),pix.samples)
                pixel=rgb.getpixel((int(pix.width*.7),int(pix.height*.5)))
                assert pixel[0]<30 and pixel[2]<70,pixel
                raw=pix.samples
                assert sum(raw[i]>150 and raw[i]-raw[i+1]>80 for i in range(0,len(raw),3))>100
                if extension=='pdf':
                    assert 'TEXT AND FIGURE STAY ABOVE' in output[0].get_text()
            print(f'PASS {extension}: private foreground, protected figure, intact vector watermark and download')


if __name__=='__main__':
    main()
