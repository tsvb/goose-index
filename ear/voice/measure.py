"""Spleeter 2stems (official v1.4.0 weights) re-run without the spleeter package, plus Silero VAD on
the separated voice. measure(path) -> small arrays at 0.5 s; no audio is written anywhere."""
import os, subprocess
from pathlib import Path
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3"); os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
import numpy as np, tensorflow as tf, onnxruntime as ort
MODELS = Path(__file__).parent.parent / "data/voice-models"
TH = int(os.environ.get("VOX_THREADS", "3"))
tf.config.threading.set_intra_op_parallelism_threads(TH); tf.config.threading.set_inter_op_parallelism_threads(1)
SR, N, H, T, F, STEP = 44100, 4096, 1024, 512, 1024, 0.5
r = tf.train.load_checkpoint(str(MODELS / "spl/model"))
g = lambda n: tf.constant(r.get_tensor(n))
nm = lambda base, i: base if i == 0 else f"{base}_{i}"

def make(k):
    c = [(g(nm("conv2d", 7*k+i)+"/kernel"), g(nm("conv2d", 7*k+i)+"/bias")) for i in range(7)]
    d = [(g(nm("conv2d_transpose", 6*k+i)+"/kernel"), g(nm("conv2d_transpose", 6*k+i)+"/bias")) for i in range(6)]
    b = [[g(nm("batch_normalization", 12*k+i)+"/"+x) for x in ("moving_mean", "moving_variance", "beta", "gamma")] for i in range(12)]
    bn = lambda x, i: tf.nn.batch_normalization(x, *b[i], 1e-3)
    def net(x):
        skip, y = [], x
        for i in range(6):
            z = tf.nn.conv2d(y, c[i][0], 2, "SAME") + c[i][1]
            skip.append(z); y = tf.nn.leaky_relu(bn(z, i), 0.2)
        y = skip[5]
        for i in range(6):
            s = tf.shape(y); ker = d[i][0]
            y = tf.nn.conv2d_transpose(y, ker, [s[0], s[1]*2, s[2]*2, ker.shape[2]], 2, "SAME") + d[i][1]
            y = bn(tf.nn.relu(y), 6+i)
            if i < 5: y = tf.concat([skip[4-i], y], -1)
        return tf.sigmoid(tf.nn.conv2d(y, c[6][0], 1, "SAME", dilations=2) + c[6][1]) * x
    return net
nets = [make(0), make(1)]

@tf.function(input_signature=[tf.TensorSpec([None, T, F, 2], tf.float32)])
def mask(x):
    v, a = nets[0](x)**2, nets[1](x)**2
    return (v + 5e-11) / (v + a + 1e-10)

win = tf.signal.hann_window(N, periodic=True)
VAD = ort.SessionOptions(); VAD.intra_op_num_threads = 1; VAD.inter_op_num_threads = 1
vad = ort.InferenceSession(str(MODELS) + "/silero/silero_vad/data/silero_vad.onnx", VAD, providers=["CPUExecutionProvider"])

def run_vad(y16):
    st, sr = np.zeros((2, 1, 128), np.float32), np.array(16000, np.int64)
    ctx, out = np.zeros((1, 64), np.float32), []
    for i in range(0, len(y16) - 511, 512):
        x = y16[None, i:i+512].astype(np.float32)
        p, st = vad.run(None, {"input": np.concatenate([ctx, x], 1), "state": st, "sr": sr})
        ctx = x[:, -64:]; out.append(p[0, 0])
    return np.array(out, np.float32)  # one per 32 ms

FR = np.arange(F) * SR / N
E_ = np.geomspace(80, 10000, 33)
BANDS = np.stack([((FR >= a) & (FR < b)) for a, b in zip(E_[:-1], E_[1:])]).astype(np.float32)
MIDI = 12*np.log2(np.maximum(FR, 1)/440)
CH = np.zeros((12, F), np.float32); ok = (FR > 200) & (FR < 2000)
CH[np.round(MIDI[ok]).astype(int) % 12, np.nonzero(ok)[0]] = 1

def decode(path, a=None, d=None):
    cmd = ["ffmpeg", "-v", "error", "-nostdin"] + (["-ss", str(a)] if a is not None else []) + (["-t", str(d)] if d else [])
    raw = subprocess.run(cmd + ["-i", path, "-map", "0:a:0", "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, 2)

def measure(y, keep=False):
    """y (n,2) float at 44.1k. Per 32-band powers of mix and voice, voice chroma, VAD on voice and on mix."""
    dur = len(y)/SR
    y = y / (np.sqrt(np.mean(y**2)) + 1e-9) * 0.1          # tapes differ in level; the net sees level
    nseg = int(np.ceil((len(y) + N) / (H*T))); CHUNK = 4
    pad = np.zeros((N//2 + nseg*T*H + N, 2), np.float32); pad[N//2:N//2+len(y)] = y   # frame i centered on i*H
    mixp, voxp, chro, wav, mono = [], [], [], [], []
    tail = np.zeros(N, np.float32)
    for s in range(0, nseg, CHUNK):
        k = min(CHUNK, nseg - s)
        seg = pad[s*T*H:(s+k)*T*H + N - H]
        S = tf.signal.stft(tf.constant(seg.T.copy()), N, H, window_fn=lambda n, dtype: win)   # (2, k*T, N/2+1)
        A = tf.abs(S)[:, :, :F]
        m = mask(tf.reshape(tf.transpose(A, [1, 2, 0]), [k, T, F, 2]))
        m = tf.transpose(tf.reshape(m, [k*T, F, 2]), [2, 0, 1])
        P = tf.reduce_mean(A**2, 0).numpy(); V = tf.reduce_mean((A*m)**2, 0).numpy()
        mixp.append(P @ BANDS.T); voxp.append(V @ BANDS.T); chro.append(V @ CH.T)
        Sv = tf.pad(tf.reduce_mean(S[:, :, :F]*tf.cast(m, tf.complex64), 0), [[0, 0], [0, N//2+1-F]])
        o = tf.signal.inverse_stft(Sv, N, H, window_fn=tf.signal.inverse_stft_window_fn(H, lambda n, dtype: win)).numpy()
        o[:N] += tail; tail = np.concatenate([o[k*T*H:], np.zeros(N)])[:N].astype(np.float32); wav.append(o[:k*T*H])
    P, V, C = map(np.concatenate, (mixp, voxp, chro))
    v = np.concatenate(wav)[N//2:N//2+len(y)]
    from scipy.signal import resample_poly
    def vd(x):
        x = resample_poly(x, 160, 441).astype(np.float32)
        return run_vad(x * 0.07 / (np.sqrt(np.mean(x**2)) + 1e-9))
    pv, pm = vd(v), vd(y.mean(1))
    n = int(np.ceil(dur/STEP)); t = np.arange(n+1)*STEP
    def pool(x, dt):
        i = np.clip(np.round(t/dt).astype(int), 0, len(x)-1); c = np.concatenate([np.zeros((1,)+x.shape[1:]), np.cumsum(x, 0, dtype=np.float64)])
        j = np.maximum(i[1:], i[:-1]+1); return ((c[j]-c[i[:-1]]) / (j-i[:-1]).reshape(-1, *[1]*(x.ndim-1))).astype(np.float32)
    out = dict(duration=np.float32(dur), mix=pool(P, H/SR), vox=pool(V, H/SR), chroma=pool(C, H/SR), vadv=pool(pv, 512/16000), vadm=pool(pm, 512/16000))
    return (out, v) if keep else out
