#!/usr/bin/env python3
"""Use the pinned BMAD merge and party functions with an explicit target root."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'baseline/_bmad/scripts'))
from config_utils import load_central_config, load_customization

DISCOVERY_SKILLS = {
    'bmad-help', 'bmad-party-mode', 'bmad-brainstorming', 'bmad-product-brief',
    'bmad-prd', 'bmad-prfaq', 'bmad-spec', 'bmad-ux', 'bmad-architecture',
    'bmad-create-epics-and-stories', 'bmad-deep-recon', 'bmad-forge-idea',
    'bmad-advanced-elicitation', 'bmad-review', 'bmad-cis-design-thinking',
    'bmad-cis-innovation-strategy', 'bmad-cis-problem-solving', 'bmad-cis-storytelling',
}
ALIASES = {'bmad-create-prd': 'bmad-prd', 'bmad-edit-prd': 'bmad-prd',
           'bmad-validate-prd': 'bmad-prd', 'bmad-create-architecture': 'bmad-architecture'}
MODES = {'session', 'auto', 'subagent', 'agent-team'}

def skill(project, name):
    directory = (ROOT / 'skills' / name).resolve()
    if directory.parent != (ROOT / 'skills').resolve() or not (directory / 'SKILL.md').is_file():
        raise ValueError('No installed BMAD skill: ' + name)
    customization = load_customization(project, directory) if (directory / 'customize.toml').is_file() else {}
    return {'name': name, 'root': str(directory), 'text': (directory / 'SKILL.md').read_text(), 'customization': customization}

def resolve(project, selection):
    uninitialized = selection.get('kind') == 'catalog' and not (project / '_bmad/config.toml').exists()
    config = load_central_config(ROOT / 'baseline' if uninitialized else project)
    agents = config.get('agents', {})
    party_skill = skill(project, 'bmad-party-mode')
    workflow = party_skill['customization'].get('workflow', {})
    spec = importlib.util.spec_from_file_location('bmad_party', Path(party_skill['root']) / 'scripts/resolve_party.py')
    party = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(party)
    collective, index, installed = party.build_collective(agents, workflow.get('party_members', []))
    groups = workflow.get('party_groups', [])
    result = {'project': str(project), 'uninitialized': uninitialized, 'config': config, 'agents': agents, 'groups': party.group_menu(groups), 'specWorkflow': skill(project, 'bmad-spec')['customization'].get('workflow', {})}
    kind = selection.get('kind', 'role')
    if kind == 'catalog':
        return result
    if kind == 'role':
        token = selection.get('name', 'analyst').lower()
        matches = [code for code, info in agents.items() if token in {code.lower(), code.removeprefix('bmad-agent-').removeprefix('bmad-').lower(), str(info.get('name', '')).lower(), str(info.get('title', '')).lower()}]
        if len(matches) != 1:
            raise ValueError('Unknown or ambiguous BMAD role: ' + token)
        result.update(selection={'kind': 'role', 'name': matches[0]}, skill=skill(project, matches[0]))
    elif kind == 'skill':
        name = ALIASES.get(selection.get('name'), selection.get('name'))
        if name not in DISCOVERY_SKILLS:
            raise ValueError('Skill is not enabled for discovery; use /build or the native client: ' + str(name))
        result.update(selection={'kind': 'skill', 'name': name}, skill=skill(project, name))
        if selection.get('persona'):
            if selection['persona'] not in agents:
                raise ValueError('Unknown retained persona')
            result['selection']['persona'] = selection['persona']
            result['persona'] = skill(project, selection['persona'])
    elif kind == 'party':
        mode = selection.get('mode') or workflow.get('party_mode', 'session')
        if mode not in MODES:
            raise ValueError('Unknown party mode: ' + str(mode))
        group = selection.get('group') or (None if selection.get('installed') else workflow.get('default_party'))
        if group:
            entry = party.find_group(groups, group)
            if entry is None:
                raise ValueError('Unknown party group: ' + group + '; available: ' + ', '.join(g['id'] for g in party.group_menu(groups)))
            room = party.group_detail(entry, collective, index)
        else:
            room = {'active': 'installed', 'members': [collective[c] for c in installed], 'memory_enabled': bool(workflow.get('party_memory', True))}
        if room.get('unresolved'):
            raise ValueError('Unresolved party members: ' + str(room['unresolved']))
        room.update(party_mode=mode, installed_agents_resolved=True)
        result.update(selection={**selection, 'kind': 'party'}, skill=party_skill, party=room)
    else:
        raise ValueError('Unknown discovery selection')
    return result

if __name__ == '__main__':
    try:
        print(json.dumps(resolve(Path(sys.argv[1]).resolve(), json.loads(sys.argv[2])), ensure_ascii=False))
    except Exception as error:
        sys.stderr.write(str(error) + '\n')
        sys.exit(1)
