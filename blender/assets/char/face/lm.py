import mediapipe as mp, numpy as np, sys, cv2
from mediapipe.tasks.python import vision, BaseOptions
opt = vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path='/tmp/gf/face_landmarker.task'), num_faces=1)
det = vision.FaceLandmarker.create_from_options(opt)
for p in sys.argv[1:]:
    im = cv2.cvtColor(cv2.imread(p), cv2.COLOR_BGR2RGB)
    r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(im)))
    if not r.face_landmarks: print(p, 'NO FACE'); continue
    L = np.array([[l.x * im.shape[1], l.y * im.shape[0]] for l in r.face_landmarks[0]])
    np.save(p.rsplit('.', 1)[0] + '_lm.npy', L); print(p, L.shape)
    v = cv2.imread(p)
    for x, y in L: cv2.circle(v, (int(x), int(y)), max(1, im.shape[0] // 500), (0, 255, 0), -1)
    cv2.imwrite(p.rsplit('.', 1)[0] + '_lm.jpg', cv2.resize(v, (800, 800)))
