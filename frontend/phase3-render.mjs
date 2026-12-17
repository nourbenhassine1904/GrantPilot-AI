import {readFileSync} from 'node:fs'
import {createServer} from 'vite'
import {createElement as h} from 'react'
import {renderToStaticMarkup as render} from 'react-dom/server'
import {MemoryRouter} from 'react-router'
import assert from 'node:assert/strict'

const base = '../eval/final_validation/phase3/'
const http = JSON.parse(readFileSync(base+'http_final.json','utf8'))
const answers = JSON.parse(readFileSync(0,'utf8'))
const server = await createServer({server:{middlewareMode:true, hmr:false}, appType:'custom', optimizeDeps:{noDiscovery:true}})
try {
  const load = name => server.ssrLoadModule('/src/components/'+name+'.tsx')
  const {TopicCard} = await load('TopicCard')
  const {EligibilityResultView, DocumentsList} = await load('Compliance')
  const {AgentAnswer} = await load('AgentAnswer')
  const topics=http['/api/calls'][0].response.results
  let docs=0, statuses=0
  for(const topic of topics){
    const html=render(h(MemoryRouter,null,h(TopicCard,{topic,selected:false,onToggleCompare:()=>{}})))
    for(const text of [topic.topic_id,'EUR '+topic.indicative_budget.toFixed(2)+' M','p. '+topic.field_pages.indicative_budget[0],topic.deadline.slice(0,4)]){
      assert.ok(html.includes(text),text)
    }
    const path='/api/calls/'+topic.topic_id
    const result=http[path+'/documents'][0].response
    const rendered=render(h(DocumentsList,{result}))
    for(const item of result.documents){
      assert.ok(rendered.includes(render(item.name)),item.name)
      docs++
    }
    for (const row of http[path+'/eligibility']||[]){
      const text=render(h(EligibilityResultView,{result:row.response}))
      const expected={SATISFIED:'this is not an eligibility decision',NOT_SATISFIED:'At least one documented condition',INDETERMINATE:'Incomplete assessment'}
      assert.ok(text.includes(expected[row.response.overall]))
      statuses++
    }
  }
  for(const [id,response] of Object.entries(answers)){
    const result=render(h(AgentAnswer,{response}))
    assert.ok(result.includes({high:'High confidence',partial:'Partial confidence',insufficient:'Insufficient evidence'}[response.confidence.level]),id)
    for (const source of response.sources) assert.ok(result.includes(source.document),id+' '+source.document)
    if(id==='dat-06')assert.ok(result.includes('15.75')&&result.includes('191'))
  }
  console.log(JSON.stringify({topics:topics.length,docs,statuses,answers:Object.keys(answers)}))
} finally {
  await server.close()
}
