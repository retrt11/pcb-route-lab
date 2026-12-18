import os,sys,time,types
from pathlib import Path
B=Path(__file__).resolve().parent
E=B/'engine'; G=E/'GPT_SoVITS'
sys.path[:0]=[str(B/'vdeps'),str(E),str(G)]
os.chdir(E)
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',PYTHONUTF8='1',OMP_NUM_THREADS='3',MKL_NUM_THREADS='3')
import torch,numpy as np, soundfile as sf
print('torch',torch.__version__,torch.cuda.is_available(),flush=True)
torch.set_num_threads(3)
import jieba, jieba.posseg
sys.modules['jieba_fast']=jieba
sys.modules['jieba_fast.posseg']=jieba.posseg
import warnings
warnings.filterwarnings('ignore',category=FutureWarning)
from text.cleaner import clean_text
from text import cleaned_text_to_sequence
from transformers import AutoModelForMaskedLM,AutoTokenizer,HubertModel
from AR.models.t2s_model import Text2SemanticDecoder
from module.models import SynthesizerTrn
from module.mel_processing import spectrogram_torch
print('Modules ready',flush=True)
