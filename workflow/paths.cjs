'use strict';
// Where this machine keeps its code checkouts and the exec-team runtime.
// Defaults match the original layout (~/code, ~/code/exec-team); set
// EXECUTABLE_CODE_ROOT or EXEC_TEAM_DIR on a machine laid out differently.
const os = require('node:os'), path = require('node:path');

// A leading ~ means the home folder, as it does for manage.py.
const expand = (value, home) => path.resolve(value.replace(/^~(?=$|\/)/, home));

function codeRoot(home = os.homedir(), env = process.env) {
    return env.EXECUTABLE_CODE_ROOT ? expand(env.EXECUTABLE_CODE_ROOT, home) : path.join(home, 'code');
}

function execTeamDir(home = os.homedir(), env = process.env) {
    return env.EXEC_TEAM_DIR ? expand(env.EXEC_TEAM_DIR, home) : path.join(codeRoot(home, env), 'exec-team');
}

// The state folder. ~/.local/state/agentic-flow once that folder exists; otherwise the earlier name,
// so a machine set up before the rename keeps the folder its running work is in. The machine set-up
// creates the new folder on a machine that has neither. A link at the new name does not count: the
// cleanup tool refuses linked state, so a link must not be able to bridge the two names.
function stateHome(home = os.homedir(), env = process.env) {
    const fresh = path.join(home, '.local/state/agentic-flow');
    try {
        if (require('node:fs').lstatSync(fresh).isDirectory()) return fresh;
    }
    catch { /* not there */ }
    return path.join(home, '.local/state/executable-workflow');
}

module.exports = { codeRoot, execTeamDir, stateHome };
