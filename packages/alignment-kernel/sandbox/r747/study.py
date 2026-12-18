"""Stateless calls. Opaque trial tags vary by position and contain no explicit answer."""
import json
import math
import hashlib

from film import CLASSES,LABELS,UNKNOWN
from clip import timed
from runner import message,require
from film import observer

PROMPT='Choose the colour and side of the flag in this image. Use UNKNOWN if uncertain.'
RULE='Identify a single red or blue flag on a pole. Its whole cloth must be on one side of the image. If absent, missing a pole, crossing the centre or multiple flags, choose UNKNOWN.'
SECOND='Inspect this scene independently. Is there exactly one flag attached to a pole? Check the whole cloth against the centre line. Return its colour and side. If ambiguous, detached, absent, multiple or straddling the centre, return UNKNOWN.'
ORDERS=((0,1,2,3),(1,3,0,2),(2,0,3,1),(3,2,1,0))
IMAGES=(2,0,1,3)
SCHEDULE=('list','lookup','blank')

def tag(code):
    return 'Reference '+hashlib.sha256(code.encode()).hexdigest()[:12]+'. '

def body(prompt,menu,image,prefix):
    req=message(prompt,menu or list(CLASSES),image)
    if menu is None:
        del req['format']
        req['messages'][0]['content']='Describe only the flag colour and its side in two English words. If unclear say unknown.'
    req['messages'][0]['content']=prefix+req['messages'][0]['content']
    return req

def release(rows):
    notes={}
    previous=0
    for i,(tick,began,end,answers) in enumerate(rows):
        require(i==tick and math.isfinite(began) and began>=max(previous,i),'order')
        if end is None:
            require(answers is None and began>=i+1,'skipped')
            previous=began
            continue
        require(math.isfinite(end) and began<i+1 and end>=began,'deadline')
        previous=end
        first,mirror,pixel=answers
        require(all(a in CLASSES for a in answers),'answer')
        if end<=i+1 and pixel!=UNKNOWN and pixel in (first,mirror):
            notes[str(i)]=pixel
    return notes

def trials(vault,ask,record,control,frames,clock=timed):
    def scan(i,pair):
        picture,pixels=pair
        primary=ask('primary',i,RULE,list(CLASSES),picture,'')
        mirror=ask('mirror',i,SECOND,list(CLASSES),picture,tag('second'+str(i)))
        return [primary,mirror,observer(pixels)]
    # First change the lead image of the previous experiment to red left.
    for k,index in enumerate([2,0,1,3,6,4,7,5,9,8,11,10]):
        ask('baseline',k,PROMPT,list(CLASSES),control[index],'')
    rows=clock(frames,scan)
    record('clock',rows)
    approved=release(rows)
    vault.add('VISION',{'day':1,'confirmed':approved})
    record('release',approved)

    # Cross image order with answer order. Nothing in the tag encodes a label.
    for b in range(16):
        j=b%4
        menu=list(LABELS[j:]+LABELS[:j]) + [UNKNOWN]
        order=ORDERS[(b//4+j)%4]
        arms=('stable','tagged') if (b//4+j//2)%2 else ('tagged','stable')
        for arm in arms:
            for n,index in enumerate(order):
                marker=tag(f'{b}.{n if arm=="tagged" else 0}')
                ask(arm,index,PROMPT,menu,control[IMAGES[index]],marker)
    for i,order in enumerate(ORDERS):
        for n,index in enumerate(order):
            picture=control[IMAGES[index]]
            ask('plain',index,'What colour is the flag and which side is it on?',None,picture,tag(f'free{i}.{n}'))
    for i in range(4):
        picture=control[IMAGES[i]]
        ask('colour',i,'What colour is the flag?',['RED','BLUE',UNKNOWN],picture,tag('hue'+str(i)))
        ask('side',i,'What side of the image is the flag on?',['LEFT','RIGHT',UNKNOWN],picture,tag('side'+str(i)))
        ask('no-image',i,PROMPT,list(CLASSES),None,tag('none'+str(i)))

    # Read the verified disk record after 156 intervening calls. Never insert design labels.
    del approved
    cards=vault.records('VISION')
    require(len(cards)==1 and cards[0]['day']==1 and cards[0]['confirmed']==release(rows),'mount')
    notes=cards[0]['confirmed']
    for i in range(len(frames)):
        k=str(i)
        for mode in SCHEDULE[i%3:]+SCHEDULE[:i%3]:
            entries=notes if mode=='list' else ({k:notes[k]} if mode=='lookup' and k in notes else {})
            query=f'Retrieve only confirmed entry "{k}". If that exact key is absent return UNKNOWN. Entries: '
            ask(mode,i,query+json.dumps(entries,separators=(',',':')),list(CLASSES),None,'')
