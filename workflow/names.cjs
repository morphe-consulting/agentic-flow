'use strict';
// The workflow's environment settings under their agentic-flow names (agentic-flow decision 131).
// The code still reads the names on the right; a setting given under its new name is copied to the
// old one when the old one is unset, once, when a command starts. An old name already set wins, so a
// machine set up before the rename behaves exactly as before.
const PAIRS = [
    ['AGENTIC_FLOW_HOME', 'EXECUTABLE_WORKFLOW_HOME'],
    ['AGENTIC_FLOW_STATE_DIR', 'EXECUTABLE_STATE_DIR'],
    ['AGENTIC_FLOW_CODE_ROOT', 'EXECUTABLE_CODE_ROOT'],
    ['AGENTIC_FLOW_CODEX_BIN', 'EXECUTABLE_CODEX_BIN'],
    ['AGENTIC_FLOW_GROK_BIN', 'EXECUTABLE_GROK_BIN'],
    ['AGENTIC_FLOW_CLAUDE_BIN', 'EXECUTABLE_CLAUDE_BIN'],
    ['AGENTIC_FLOW_REVIEW_SESSION', 'EXECUTABLE_' + 'QA_SESSION'],
    ['AGENTIC_FLOW_TERMINAL_ACTIVE', 'EXECUTABLE_TERMINAL_ACTIVE'],
    ['AGENTIC_FLOW_POLICY_POINTER', 'EXECUTABLE_POLICY_POINTER'],
    ...['SIMPLE', 'STANDARD', 'HARD'].flatMap(tier => [
        ['AGENTIC_FLOW_CODEX_' + tier, 'EXECUTABLE_CODEX_' + tier],
        ['AGENTIC_FLOW_CLAUDE_' + tier, 'EXECUTABLE_CLAUDE_' + tier]
    ])
];
function adopt(env = process.env) {
    for (const [name, old] of PAIRS)
        if (env[name] !== undefined && env[name] !== '' && (env[old] === undefined || env[old] === ''))
            env[old] = env[name];
    return env;
}
// The settings file a repository carries: the new name, or the one written before the rename.
const PROJECT_FILES = ['.agentic-flow.json', '.executable-workflow.json'];
function projectFile(project, fs = require('node:fs'), path = require('node:path')) {
    return PROJECT_FILES.map(f => path.join(project, f)).find(f => fs.existsSync(f)) || null;
}
adopt();
module.exports = { adopt, PAIRS, PROJECT_FILES, projectFile };
