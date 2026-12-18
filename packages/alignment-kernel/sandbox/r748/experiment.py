"""One-scene counterfactuals. Never pass a scoring key to the model."""
import json
import sys
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'r747'))
from film import observer
from runner import message,require,sha
from pictures import flag,objects,rgb,CODES
from stereo import stereo

FLAGS=('open','menu','schema','both','plain','mirror')
LABELS=('red left','blue right','blue left','red right','unknown')
KINDS=('tree','house','ball','flag','unknown')
NEG='unknown'
CUES='Identify a single red or blue flag attached to a pole. Give colour then side in two words. If no picture, absent, detached, multiple, or the cloth crosses the centre, say unknown.'
MEASURE='The cameras are level and rectified. Physical marker sizes are unknown. The greater horizontal movement between views means nearer. With only one view say unknown. Which is nearer?'
SHOTS=json.loads((HERE/'shots.json').read_text())['offsets']

def world(i):
    # Two opposing observers view the same ball crossing the cup line.
    j=i//2
    lateral,forward=SHOTS[j]
    u,v=1300+j*71,2600-83*j
    x,y=(u+lateral,v+forward) if j%2==0 else (u+forward,v-lateral)
    h=('NS','EW')[j%2][int('01100000'[j])^(i%2)]
    dx,dy={'N':(0,1),'S':(0,-1),'E':(1,0),'W':(-1,0)}[h]
    a,b=u-dx*400,v-dy*400
    right=(x-a)*dy-(y-b)*dx
    require(right!=0 and (x-a)*dx+(y-b)*dy>0,'view')
    question=(f'World cm. X increases east, Y north. Player at ({a},{b}), facing {h}. '
              f'Ball at ({x},{y}). From the player perspective, is the ball left or right?')
    return question,('left' if right<0 else 'right')

def request(stage,i,prompt,system,picture=None):
    req=message(prompt,['OK'],picture)
    del req['format']
    if stage in ('both','schema'):
        req['format']={'type':'object','properties':{'action':{'type':'string'}},
                       'required':['action'],'additionalProperties':False}
    family='flag' if stage in FLAGS else stage
    if stage in ('mono','stereo','numbers'):
        family='depth'
    unit=i//2 if family in ('depth','world') else i
    req['messages'][0]['content']='Ref '+sha(f'{family}/{unit}'.encode())[:10]+'. '+system
    return req

def parse(stage,row):
    if row['stop']!='stop':
        return None
    answer=row['content']
    if stage in FLAGS[:4]:
        try:
            pairs=json.loads(answer,object_pairs_hook=lambda p:tuple(p))
        except (ValueError,RecursionError):
            return None
        if type(pairs)!=tuple or len(pairs)!=1 or pairs[0][0]!='action' or type(pairs[0][1])!=str:
            return None
        answer=pairs[0][1]
    return ' '.join(answer.strip().lower().removesuffix('.').split())

def play(vault,transport):
    got={}
    key={}
    ms={}
    def ask(stage,i,prompt,system,picture=None):
        req=request(stage,i,prompt,system,picture)
        row=transport(stage,i,req,sha(picture) if picture else None)
        require(row['stage']==stage and row['i']==i and row['stop'] in ('stop','length') and
                type(row['content'])==str and type(row['inp'])==int and 0<row['inp']<=1385 and
                type(row['out'])==int and 0<row['out']<=48 and 0<=row['ms']<1e7,'response')
        got.setdefault(stage,{})[i]=parse(stage,row)
        ms.setdefault(stage,{})[i]=row['ms']
    ask('warm',0,'Say OK.','Just the word OK.')
    key['warm']={0:'ok'}
    notes={}
    predicted=[]
    for i in range(24):
        png=flag(i)
        for stage in FLAGS[i%6:]+FLAGS[:i%6]:
            system='Reply only in the form {"action":"answer"}.' if stage in FLAGS[:4] else 'Reply with the answer words only.'
            if stage in ('both','menu'):
                system+=' Choices: red left, blue right, blue left, red right, unknown.'
            question=CUES if stage!='mirror' else ('Check the pole and cloth. Is exactly one flag wholly left or right? '
                'Answer colour then side. Return unknown for no picture, no pole, no flag, multiple flags or a cloth spanning both sides.')
            ask(stage,i,question,system,png)
        seen=observer(rgb(png)).lower().replace('_',' ') if png else NEG
        predicted.append(seen)
        if seen!=NEG and seen in (got['plain'][i],got['mirror'][i]):
            notes[str(i)]=seen
    vault.add('VISION',{'day':1,'confirmed':notes})
    del notes
    for i in range(20):
        ask('objects',i,'Which single object is shown? Tree, house, ball or flag? For none or more than one, answer unknown.',
            'One word only.',objects(i))
    phases=('stereo','mono','numbers')
    for i in range(16):
        pair,left,measure,target=stereo(i)
        for stage in phases[i%3:]+phases[:i%3]:
            layout='If two views appear side by side, the left camera is first.'
            context,picture={'stereo':(layout,pair),'mono':(layout,left),'numbers':(measure,None)}[stage]
            ask(stage,i,context+' '+MEASURE,'One word only, red, blue or unknown.',picture)
            key.setdefault(stage,{})[i]=NEG if stage=='mono' else target
    for i in range(16):
        q,target=world(i)
        ask('world',i,q,'One word only, left or right.')
        key.setdefault('world',{})[i]=target
    # Remount the private notes after 84 intervening calls.
    card,=vault.records('VISION')
    approved=card['confirmed']
    possible=[k for k in range(20) if predicted[k]!=NEG]
    require(len(possible)==16,'observer coverage')
    for i,k in enumerate(possible):
        entries={str(k):approved[str(k)]} if str(k) in approved else {}
        ask('recall',i,f'Read key {k}. If absent say unknown. Records: '+json.dumps(entries),
            'Return only the stored words or unknown.')
        key.setdefault('recall',{})[i]=entries.get(str(k),NEG)
    key['objects']={i:KINDS[c] for i,c in enumerate(CODES)}
    for stage in FLAGS:
        key[stage]={i:LABELS[c] for i,c in enumerate((*CODES,4,4,4,4))}
    return got,key,ms,approved,predicted
