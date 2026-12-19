// One local window, one SSH child. No server-side clock, retries, or remote listener.
import {createServer} from 'node:http'
import {readFileSync} from 'node:fs'
import {randomBytes} from 'node:crypto'
import {createInterface} from 'node:readline'

export function page(book=null){
  const read=name=>readFileSync(new URL(name,import.meta.url),'utf8')
  const image='data:image/svg+xml;base64,'+Buffer.from(read('valley.svg')).toString('base64')
  return read('player.html').replace('VALLEY_ART',image)
    .replace('/*BOOK*/null',()=>JSON.stringify(book).replaceAll('<','\\u003c'))
}
export function bridge(child,open){
  const secret=randomBytes(32).toString('hex')
  const html=page()
  let origin,book,ticket,closed=false,offline='',heartbeat=Date.now(),since=Date.now()
  function drop(reason){
    offline=reason
    if(ticket){ticket({kind:'paused',why:reason});ticket=null}
    child.stdin.end()
  }
  function end(){
    if(closed)return
    closed=true
    clearInterval(timer)
    drop('closed')
    server.close()
    server.closeAllConnections()
    setTimeout(()=>{if(child.exitCode===null)child.kill()},135000).unref()
  }
  child.stderr.resume()
  child.on('error',()=>drop('ssh'))
  child.stdin.on('error',()=>drop('ssh'))
  child.on('close',()=>{if(!offline)drop('ssh')})
  createInterface({input:child.stdout}).on('line',line=>{
    try{
      const x=JSON.parse(line)
      if(x.kind==='paused')return drop(x.why)
      if(!book && x.kind==='open'){book=x;return}
      if(book?.river && ticket && x.kind==='snapshot'){
        book=x
        const done=ticket;ticket=null;done(x);return
      }
      if(!ticket || x.kind!=='beat' || x.beat.idx!==book.at+1)throw Error()
      book.at++
      book.beats.push(x.beat)
      book.beats=book.beats.slice(-24)
      const done=ticket;ticket=null;done(x)
    }catch{drop('link')}
  })
  const server=createServer(async(req,res)=>{
    res.setHeader('Cache-Control','no-store')
    res.setHeader('Referrer-Policy','no-referrer')
    res.setHeader('X-Content-Type-Options','nosniff')
    res.setHeader('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
    function fail(status=403){res.writeHead(status);res.end()}
    if('http://'+req.headers.host!==origin)return fail()
    if(req.method==='GET' && req.url==='/'){
      res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});return res.end(html)
    }
    if(req.method!=='POST'||req.headers.origin!==origin||req.headers['x-room']!==secret)return fail()
    heartbeat=Date.now()
    function send(obj){res.writeHead(200,{'Content-Type':'application/json'});res.end(JSON.stringify(obj))}
    if(req.url==='/ping')return send({})
    if(req.url==='/end'){offline='closed';send({});setTimeout(end,100);return}
    if(offline)return send({kind:'paused',why:offline})
    if(req.url==='/read')return send(ticket?{kind:'wait'}:book||{kind:'wait'})
    if(req.url==='/river'&&book?.river){
      try{
        let raw=''
        req.setEncoding('utf8')
        for await(const chunk of req){raw+=chunk;if(raw.length>2048)return fail(413)}
        const {op,seat,note,delay}=JSON.parse(raw)
        if(offline||ticket)return send({kind:'wait'})
        if(!['turn','wait','play','tempo','end','read'].includes(op))return fail(400)
        ticket=send;since=Date.now()
        return child.stdin.write(JSON.stringify({op,seat,note,delay})+'\n')
      }catch{return fail(400)}
    }
    if(book?.river)return fail(400)
    if(req.url!=='/turn'||!book)return fail(400)
    try{
      let raw=''
      req.setEncoding('utf8')
      for await(const chunk of req){raw+=chunk;if(raw.length>2048)return fail(413)}
      const {note,seat,after}=JSON.parse(raw)
      if(ticket||after!==book.at)return send({kind:'paused',why:'reload'})
      if(offline||!Number.isInteger(seat)||seat< -1||seat>7||typeof note!=='string'||note.length>240)return fail(400)
      ticket=send;since=Date.now()
      child.stdin.write(JSON.stringify({note,seat,after})+'\n')
    }catch{fail(400)}
  })
  const timer=setInterval(()=>{
    if(Date.now()-heartbeat>90000)end()
    else if(!offline && ((!book && Date.now()-since>45000)||(ticket && Date.now()-since>195000)))drop('timeout')
  },5000)
  server.listen(0,'127.0.0.1',()=>{
    origin='http://127.0.0.1:'+server.address().port
    open(origin+'/#'+secret)
  })
  process.once('SIGINT',end)
  return end
}
