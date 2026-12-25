from PIL import Image
import os, json
base = r'E:/boardwise/.tmp_ref_calib/blind03'
out = r'E:/boardwise/docs/verification/ref-calib-1226/stages/03-review/critic-a/zoom'
info = {}
for n in ['S1_A','S1_B','S2_A','S2_B','S3_A','S3_B','S4_A','S4_B','S5_A','S5_B']:
    im = Image.open(os.path.join(base, n + '.png'))
    info[n] = im.size
# S1_A crop around circuit
imA = Image.open(os.path.join(base, 'S1_A.png'))
w,h = imA.size
imA.crop((int(w*0.02), int(h*0.03), int(w*0.34), int(h*0.30))).resize((int(w*0.32*1.8), int(h*0.27*1.8))).save(os.path.join(out,'S1_A_crop.png'))
imB = Image.open(os.path.join(base, 'S1_B.png'))
w,h = imB.size
imB.crop((int(w*0.07), int(h*0.05), int(w*0.32), int(h*0.31))).resize((int(w*0.25*2.2), int(h*0.26*2.2))).save(os.path.join(out,'S1_B_crop.png'))
print(json.dumps(info))