import {test} from 'node:test';import assert from 'node:assert/strict';import {clinicalGuard,toolName,boundedText} from './clinical.js';
test('encounter requires check-in',()=>{assert.equal(clinicalGuard('encounter','booked'),false);assert.equal(clinicalGuard('encounter','checked_in'),true)});
test('cancelled records blocked',()=>{for(const k of ['encounter','prescription','lab_order','lab_result','invoice'])assert.equal(clinicalGuard(k,'cancelled'),false)});
test('lab results after encounter',()=>assert.equal(clinicalGuard('lab_result','completed'),true));
test('invoice requires completion',()=>{assert.equal(clinicalGuard('invoice','checked_in'),false);assert.equal(clinicalGuard('invoice','completed'),true)});
test('tool allowlist',()=>{assert.ok(toolName('appointment_status'));assert.ok(toolName('provider_availability'));for(const x of ['sql','shell','fetch',null])assert.equal(toolName(x),false)});
test('bounded clinical text',()=>{assert.equal(boundedText('   '),false);assert.equal(boundedText('x'.repeat(201)),false);assert.equal(boundedText('synthetic'),true)});
