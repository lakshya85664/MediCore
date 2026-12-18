import {test} from 'node:test';import assert from 'node:assert/strict';import {selectSources,chooseSources,canDeliver} from './integration.js';
const rows=[{source_key:'booking',content:'Policy'}];
test('valid selection',()=>assert.deepEqual(selectSources(rows,['booking']),rows));
test('unknown citation rejected',()=>assert.throws(()=>selectSources(rows,['secret'])));
test('invalid schema rejected',()=>assert.throws(()=>selectSources(rows,'booking')));
test('approved delivery only',()=>{assert.equal(canDeliver('approved'),true);assert.equal(canDeliver('pending'),false);assert.equal(canDeliver('rejected'),false)});
test('empty retrieval avoids provider',async()=>assert.deepEqual(await chooseSources([],'test'),{rows:[],mode:'deterministic'}));
