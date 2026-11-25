#!/usr/bin/env node
// Parse a restricted, non-executing subset of WoW Lua SavedVariables and
// summarize explicitly opted-in data. Account and character files are separate.

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { auditWoWSession } from './wow_anticheat.mjs';

/** Tokenize data literals only; never execute Lua. Unsupported syntax is an error. */
export function tokenizeLua(code) {
  if (typeof code !== 'string') throw new TypeError('Lua source must be a string.');
  const tokens = [];
  let i = 0;
  while (i < code.length) {
    const ch = code[i];
    if (/\s/.test(ch)) { i++; continue; }
    if (ch === '-' && code[i + 1] === '-') {
      const longComment = code.slice(i + 2).match(/^\[(=*)\[/);
      if (longComment) {
        const close = `]${longComment[1]}]`;
        const end = code.indexOf(close, i + 2 + longComment[0].length);
        if (end < 0) throw new Error('Unterminated Lua long comment.');
        i = end + close.length;
      } else {
        i += 2;
        while (i < code.length && code[i] !== '\n' && code[i] !== '\r') i++;
      }
      continue;
    }
    if (ch === '[') {
      const longString = code.slice(i).match(/^\[(=*)\[/);
      if (longString) {
        const close = `]${longString[1]}]`;
        const start = i + longString[0].length;
        const end = code.indexOf(close, start);
        if (end < 0) throw new Error('Unterminated Lua long string.');
        tokens.push({ type: 'string', value: code.slice(start, end).replace(/^(\r\n|\n\r|\r|\n)/, '') });
        i = end + close.length;
        continue;
      }
    }
    if ('{}[]=,;'.includes(ch)) { tokens.push(ch); i++; continue; }
    if (ch === '"' || ch === "'") {
      const quote = ch;
      let value = '';
      let closed = false;
      i++;
      while (i < code.length) {
        const c = code[i++];
        if (c === quote) { closed = true; break; }
        if (c === '\n' || c === '\r') throw new Error('Unterminated Lua string.');
        if (c !== '\\') { value += c; continue; }
        if (i >= code.length) break;
        const escaped = code[i++];
        const escapes = { a: '\x07', b: '\b', f: '\f', n: '\n', r: '\r', t: '\t', v: '\x0b', '\\': '\\', '"': '"', "'": "'" };
        if (Object.hasOwn(escapes, escaped)) value += escapes[escaped];
        else if (/[0-9]/.test(escaped)) {
          let digits = escaped;
          while (digits.length < 3 && /[0-9]/.test(code[i] ?? '')) digits += code[i++];
          const byte = Number(digits);
          if (byte > 255) throw new Error('Lua decimal escape exceeds 255.');
          value += String.fromCharCode(byte);
        } else if (escaped === '\n') value += '\n';
        else if (escaped === '\r') { if (code[i] === '\n') i++; value += '\n'; }
        else throw new Error(`Unsupported Lua string escape at offset ${i - 1}.`);
      }
      if (!closed) throw new Error('Unterminated Lua string.');
      tokens.push({ type: 'string', value });
      continue;
    }
    const number = code.slice(i).match(/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?/);
    if (number) {
      const value = Number(number[0]);
      if (!Number.isFinite(value)) throw new Error(`Non-finite Lua number at offset ${i}.`);
      tokens.push({ type: 'number', value });
      i += number[0].length;
      continue;
    }
    const ident = code.slice(i).match(/^[a-zA-Z_][a-zA-Z0-9_]*/);
    if (ident) {
      const word = ident[0];
      if (word === 'true' || word === 'false') tokens.push({ type: 'boolean', value: word === 'true' });
      else if (word === 'nil') tokens.push({ type: 'nil', value: null });
      else tokens.push({ type: 'ident', value: word });
      i += word.length;
      continue;
    }
    throw new Error(`Unsupported Lua character at offset ${i}.`);
  }
  return tokens;
}

/** Parse assignments and tables of literals; reject malformed/incomplete input. */
export function parseLuaTokens(tokens) {
  if (!Array.isArray(tokens)) throw new TypeError('Lua tokens must be an array.');
  let pos = 0;
  function parseValue() {
    const token = tokens[pos];
    if (token === '{') return parseTable();
    if (!token || typeof token !== 'object' || !['string', 'number', 'boolean', 'nil'].includes(token.type)) {
      throw new Error(`Expected a Lua literal at token index ${pos}.`);
    }
    pos++;
    return token.value;
  }
  function parseTable() {
    pos++;
    const fields = Object.create(null);
    let nextIndex = 1;
    let allNumeric = true;
    while (pos < tokens.length && tokens[pos] !== '}') {
      let key;
      if (tokens[pos] === '[') {
        pos++;
        const token = tokens[pos++];
        if (!token || typeof token !== 'object' || !['string', 'number'].includes(token.type)) throw new Error(`Expected a string or number table key at token index ${pos - 1}.`);
        key = token.value;
        if (tokens[pos++] !== ']') throw new Error(`Expected ']' at token index ${pos - 1}.`);
        if (tokens[pos++] !== '=') throw new Error(`Expected '=' at token index ${pos - 1}.`);
      } else if (tokens[pos]?.type === 'ident' && tokens[pos + 1] === '=') {
        key = tokens[pos].value;
        pos += 2;
      } else {
        key = nextIndex++;
      }
      if (typeof key !== 'number' || !Number.isSafeInteger(key) || key < 1) allNumeric = false;
      fields[String(key)] = parseValue();
      if (tokens[pos] === ',' || tokens[pos] === ';') pos++;
      else if (tokens[pos] !== '}') throw new Error(`Expected ',' or '}' at token index ${pos}.`);
    }
    if (tokens[pos] !== '}') throw new Error(`Unterminated Lua table (expected '}' at token index ${pos}).`);
    pos++;
    const keys = Object.keys(fields);
    if (allNumeric && keys.length && keys.every((_, index) => Object.hasOwn(fields, String(index + 1)))) {
      return Array.from({ length: keys.length }, (_, index) => fields[String(index + 1)]);
    }
    return fields;
  }
  const result = Object.create(null);
  while (pos < tokens.length) {
    if (tokens[pos] === ';') { pos++; continue; }
    if (!tokens[pos] || typeof tokens[pos] !== 'object' || tokens[pos].type !== 'ident') throw new Error(`Expected global assignment at token index ${pos}.`);
    const name = tokens[pos++].value;
    if (tokens[pos++] !== '=') throw new Error(`Expected '=' after ${name}.`);
    result[name] = parseValue();
  }
  return result;
}

export function parseLuaSource(luaSource) {
  return parseLuaTokens(tokenizeLua(luaSource));
}

const isRecord = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const finite = value => typeof value === 'number' && Number.isFinite(value);
const validScale = value => (finite(value) && value > 0) ||
  (isRecord(value) && finite(value.x) && value.x > 0 && finite(value.y) && value.y > 0);

// Lua's empty table is ambiguous; numeric-keyed tables must be dense so a
// missing sample does not silently become an adjacent transition.
function asSequence(value, name) {
  if (value == null) return [];
  if (Array.isArray(value)) return value;
  if (!isRecord(value)) throw new TypeError(`${name} must be a Lua array/table.`);
  const keys = Object.keys(value);
  if (!keys.length) return [];
  if (!keys.every(k => /^[1-9]\d*$/.test(k) && Number.isSafeInteger(Number(k))) ||
      !keys.every((_, i) => Object.hasOwn(value, String(i + 1)))) {
    throw new TypeError(`${name} must be a dense, positive numeric-keyed Lua array.`);
  }
  return Array.from({ length: keys.length }, (_, i) => value[String(i + 1)]);
}

/** Normalize account export data, retaining malformed samples as gaps/errors. */
export function normalizeSavedVariables(parsed, options = {}) {
  if (!isRecord(parsed)) throw new TypeError('Parsed SavedVariables must be an object.');
  if (!isRecord(options)) throw new TypeError('Options must be an object.');
  if (options.mapScaleYards !== undefined && !validScale(options.mapScaleYards)) {
    throw new TypeError('mapScaleYards must be a finite positive number or {x, y} dimensions.');
  }
  const config = isRecord(parsed.FidelityWoW_Config) ? parsed.FidelityWoW_Config : {};
  const isOptedIn = config.optIn === true;
  if (!isOptedIn) {
    return { character: null, realm: null, isOptedIn: false, config, telemetry: {}, movementEvents: [],
      sessionData: { trajectory: [], interrupts: [], castIntervals: [], character: null, realm: null } };
  }
  const exportData = isRecord(parsed.FidelityWoW_Export) ? parsed.FidelityWoW_Export : {};
  const telemetry = isRecord(parsed.FidelityWoW_Telemetry) ? parsed.FidelityWoW_Telemetry : {};
  const character = typeof telemetry.character === 'string' && telemetry.character ? telemetry.character : null;
  const realm = typeof telemetry.realm === 'string' && telemetry.realm ? telemetry.realm : null;
  const rawTrajectory = asSequence(exportData.trajectory ?? exportData.trajectories, 'trajectory');
  const movementEvents = asSequence(exportData.movementEvents, 'movementEvents').slice();
  const cleanTrajectory = [];

  for (const item of rawTrajectory) {
    if (!isRecord(item)) { cleanTrajectory.push(null); continue; }
    if (typeof item.state === 'string' && item.x == null && item.y == null) {
      movementEvents.push({ t: item.t, state: item.state, speed: item.speed });
      continue;
    }
    let x = item.x;
    let y = item.y;
    let scaleStatus = item.isYardScale === true ? 'yards' : 'unclassified';
    const fractional = finite(x) && finite(y) && x >= 0 && x <= 1 && y >= 0 && y <= 1 && item.isYardScale !== true;
    if (fractional) {
      const scale = item.mapScaleYards ?? options.mapScaleYards;
      if (validScale(scale)) {
        x *= typeof scale === 'number' ? scale : scale.x;
        y *= typeof scale === 'number' ? scale : scale.y;
        scaleStatus = 'converted_to_yards';
      } else scaleStatus = 'insufficient_scale_metadata';
    }
    cleanTrajectory.push({ t: item.t, x, y, z: item.z, speed: item.speed, mapID: item.mapID, segment: item.segment,
      scaleStatus, isYardScale: scaleStatus === 'yards' || scaleStatus === 'converted_to_yards' });
  }
  const interrupts = asSequence(exportData.interrupts, 'interrupts').map(ev => isRecord(ev) ? ({
    reactionTimeMs: ev.reactionTimeMs, confirmedInterrupt: ev.confirmedInterrupt,
    spellName: ev.spellName, interruptedSpell: ev.interruptedSpell
  }) : null);
  // Keep invalid/out-of-window entries in place so no transitions bridge gaps.
  const castIntervals = asSequence(exportData.castIntervals, 'castIntervals').slice();
  return {
    character, realm, isOptedIn, config, telemetry, movementEvents,
    sessionData: { trajectory: cleanTrajectory, interrupts, castIntervals, character, realm }
  };
}

/**
 * Audit an account SavedVariables file or Lua string. mapScaleYards is a
 * caller-supplied number or {x,y}; characterFile is an optional explicit
 * per-character SavedVariables path (the caller must match it to the session).
 */
export function auditSavedVariablesFile(filePathOrContent, options = {}) {
  if (typeof filePathOrContent !== 'string') throw new TypeError('A file path or Lua source string is required.');
  if (!isRecord(options)) throw new TypeError('Options must be an object.');
  const content = fs.existsSync(filePathOrContent) ? fs.readFileSync(filePathOrContent, 'utf8') : filePathOrContent;
  const parsed = parseLuaSource(content);
  const config = isRecord(parsed.FidelityWoW_Config) ? parsed.FidelityWoW_Config : {};
  // Do not normalize, inspect identity, or read an optional character file
  // before the account-wide opt-in gate has been established.
  if (config.optIn !== true) {
    return {
      schema: 'wow-syntropic-audit-v4', character: null, realm: null, overall_verdict: 'OPT_IN_REQUIRED',
      confidence: 0, evidence_score: '0/3', evidence_coverage: 0, flags: [],
      basis: 'Account telemetry must be explicitly opted in before it can be audited.', audited_at: new Date().toISOString()
    };
  }
  if (options.characterFile !== undefined) {
    if (typeof options.characterFile !== 'string' || !options.characterFile) throw new TypeError('characterFile must be a path.');
    const characterParsed = parseLuaSource(fs.readFileSync(options.characterFile, 'utf8'));
    if (!isRecord(characterParsed.FidelityWoW_Telemetry)) throw new Error('Character file does not contain FidelityWoW_Telemetry.');
    parsed.FidelityWoW_Telemetry = characterParsed.FidelityWoW_Telemetry;
  }
  return auditWoWSession(normalizeSavedVariables(parsed, options).sessionData);
}

/** Auto-discover the most recently modified account-level SavedVariables file. */
export function findLatestSavedVariables({ roots = [
  'D:/World of Warcraft/_forever_', 'D:/World of Warcraft/_retail_', 'D:/World of Warcraft/_classic_',
  'D:/World of Warcraft/_classic_era_', 'C:/Program Files (x86)/World of Warcraft/_retail_',
  'C:/Program Files (x86)/World of Warcraft/_classic_', 'C:/Program Files (x86)/World of Warcraft/_classic_era_',
  'C:/Program Files/World of Warcraft/_retail_'
] } = {}) {
  let latestFile = null;
  let latestMtime = -Infinity;
  for (const root of roots) {
    const wtfPath = path.join(root, 'WTF', 'Account');
    try {
      for (const account of fs.readdirSync(wtfPath, { withFileTypes: true })) {
        if (!account.isDirectory()) continue;
        const file = path.join(wtfPath, account.name, 'SavedVariables', 'FidelityWoW.lua');
        try {
          const stat = fs.statSync(file);
          if (stat.isFile() && stat.mtimeMs > latestMtime) { latestMtime = stat.mtimeMs; latestFile = file; }
        } catch (error) { if (error.code !== 'ENOENT') throw error; }
      }
    } catch (error) { if (error.code !== 'ENOENT') throw error; }
  }
  return latestFile;
}

function parseScale(value) {
  const parts = value.split(',');
  if (parts.length === 1 && parts[0].trim()) return Number(parts[0]);
  if (parts.length === 2 && parts.every(p => p.trim())) return { x: Number(parts[0]), y: Number(parts[1]) };
  throw new Error('--map-scale-yards expects a positive number or X,Y.');
}

async function main() {
  const args = process.argv.slice(2);
  const options = {};
  let targetFile;
  for (let i = 0; i < args.length; i++) {
    const arg = args[i];
    if (arg === '--help') {
      console.log('Usage: node wow_adapter.mjs [account-FidelityWoW.lua] [--character-file path] [--map-scale-yards N|X,Y]');
      return;
    }
    if (arg === '--map-scale-yards' || arg === '--character-file') {
      if (i + 1 >= args.length || args[i + 1].startsWith('--')) throw new Error(`${arg} requires a value.`);
      const value = args[++i];
      if (arg === '--map-scale-yards') options.mapScaleYards = parseScale(value);
      else options.characterFile = value;
    } else if (arg.startsWith('-') || targetFile) throw new Error(`Unexpected argument: ${arg}`);
    else targetFile = arg;
  }
  if (options.mapScaleYards !== undefined && !validScale(options.mapScaleYards)) {
    throw new Error('--map-scale-yards must contain finite positive dimensions.');
  }
  targetFile ??= findLatestSavedVariables();
  if (!targetFile) throw new Error('No account-level FidelityWoW.lua found; supply a path (see --help).');
  if (!fs.existsSync(targetFile)) throw new Error(`File not found: ${targetFile}`);
  console.log(JSON.stringify(auditSavedVariablesFile(targetFile, options), null, 2));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === path.resolve(process.argv[1])) {
  main().catch(error => { console.error(`Error: ${error.message}`); process.exitCode = 1; });
}
