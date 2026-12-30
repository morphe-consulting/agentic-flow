import importlib.util
import json
import os
from pathlib import Path
import tempfile
import shlex
import shutil
import subprocess
import tomllib
import unittest

SOURCE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('manage',SOURCE/'manage.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Provisioning(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name)
        self.oldroot,self.oldhome=m.ROOT,m.HOME
        m.ROOT=self.base/'shared';m.HOME=self.base/'home'
        (m.ROOT/'baseline/_bmad').mkdir(parents=True)
        (m.ROOT/'baseline/_bmad/config.toml').write_text('[core]\nproject_name="executable-os"\n')
        (m.ROOT/'skills/example').mkdir(parents=True)
        (m.ROOT/'skills/example/SKILL.md').write_text('---\nname: example\ndescription: example\n---\n')
        (m.ROOT/'relay.py').write_text('# relay\n')
        self.project=self.base/'project with spaces';self.project.mkdir()
    def tearDown(self):
        m.ROOT,m.HOME=self.oldroot,self.oldhome;self.tmp.cleanup()
    def test_preserve_and_idempotent(self):
        (self.project/'.claude').mkdir()
        settings={'permissions':{'allow':['Bash(npm test:*)']},'hooks':{'Stop':[{'hooks':[
          {'type':'command','command':'custom-stop'},
          {'type':'command','command':'python3 old/bmad_loop_hook.py Stop'}]}]}}
        (self.project/'.claude/settings.json').write_text(json.dumps(settings))
        (self.project/'CLAUDE.md').write_text('Project facts: Rails; production needs owner approval.\n')
        w=m.Writer();m.init(self.project,w);self.assertTrue(w.changes)
        doc=json.loads((self.project/'.claude/settings.json').read_text())
        self.assertEqual(doc['permissions'],settings['permissions'])
        commands=[h['command'] for x in doc['hooks']['Stop'] for h in x['hooks']]
        self.assertIn('custom-stop',commands);self.assertEqual(len(commands),2)
        self.assertIn('Project facts: Rails',(self.project/'CLAUDE.md').read_text())
        self.assertTrue((self.project/'.agents/skills/example/SKILL.md').exists())
        policy=tomllib.loads((self.project/'.bmad-loop/policy.toml').read_text())
        self.assertEqual(policy['adapter']['review']['name'],'executable-review')
        self.assertTrue((self.project/'.bmad-loop/profiles/executable-review.toml').exists())
        self.assertEqual(policy['review']['trigger'],'always')
        w2=m.Writer();m.init(self.project,w2);self.assertEqual(w2.changes,[])
    def test_init_and_machine_setup_write_the_projects_own_skills_sentence(self):
        # Story 0b: every place the block is written carries the new sentence, once, and not the old.
        (self.project/'AGENTS.md').write_text('Mine.\n')
        m.init(self.project,m.Writer());m.globals_setup(m.Writer())
        want="workflow's copy at `"+str(m.ROOT/'skills')+"`."
        for path in (self.project/'AGENTS.md',self.project/'CLAUDE.md',m.HOME/'.claude/CLAUDE.md',m.HOME/'.codex/AGENTS.md'):
            text=path.read_text()
            self.assertEqual(text.count(want),1,path);self.assertEqual(text.count(m.START),1,path)
            self.assertIn('For BMAD skills use the ones installed\nin this project',text)
            self.assertNotIn('For shared BMAD skills prefer',text)
        self.assertTrue((self.project/'AGENTS.md').read_text().startswith('Mine.\n'))
    def test_existing_bmad_data_untouched(self):
        p=self.project/'_bmad/config.toml';p.parent.mkdir()
        p.write_text('[core]\nproject_name="Unique"\n')
        state=self.project/'sprint-status.yaml';state.write_text('old-story: in-progress\n')
        w=m.Writer();m.init(self.project,w)
        self.assertEqual(p.read_text(),'[core]\nproject_name="Unique"\n')
        self.assertEqual(state.read_text(),'old-story: in-progress\n')
    def test_select_codex_preserves_other_policy(self):
        p=self.project/'.bmad-loop/policy.toml';p.parent.mkdir()
        p.write_text('[limits]\nmax_review_cycles=8\nsession_timeout_min=45\n[adapter]\nname="claude"\n[adapter.dev]\nname="claude"\n[scm]\nisolation="worktree"\n')
        m.configure_loop(self.project,m.Writer(),'codex')
        d=tomllib.loads(p.read_text())
        self.assertEqual(d['adapter']['dev']['name'],'codex')
        self.assertEqual(d['adapter']['review']['model'],'gpt-6-astra')
        self.assertEqual(d['scm']['isolation'],'worktree')
        self.assertEqual(d['limits']['session_timeout_min'],45)
    def test_global_preserves_integrations(self):
        (m.HOME/'.codex').mkdir(parents=True)
        (m.HOME/'.codex/config.toml').write_text('model="old"\nmodel_reasoning_effort="high"\nnotify=["keep"]\n[plugins.example]\nenabled=true\n')
        (m.HOME/'.claude').mkdir()
        (m.HOME/'.claude/settings.json').write_text('{"model":"my-claude","voiceEnabled":true}')
        m.globals_setup(m.Writer())
        d=tomllib.loads((m.HOME/'.codex/config.toml').read_text())
        self.assertEqual(d['notify'],['keep']);self.assertTrue(d['plugins']['example']['enabled'])
        self.assertEqual(d['model_reasoning_effort'],'medium');self.assertRegex(d['model'],r'^gpt-[0-9.]+-sol$')   # ordinary native default, not independent QA
        self.assertEqual(json.loads((m.HOME/'.claude/settings.json').read_text())['model'],'my-claude')
        before=(m.HOME/'.codex/config.toml').read_bytes()
        m.globals_setup(m.Writer())
        self.assertEqual((m.HOME/'.codex/config.toml').read_bytes(),before)
    def test_global_setup_keeps_the_registry_in_its_own_home(self):
        m.globals_setup(m.Writer())
        roots=json.loads((m.HOME/'.local/state/agentic-flow/install-roots.json').read_text())
        self.assertEqual(roots,[str(m.ROOT)])
    def test_first_move_after_upgrade_migrates_old_hooks(self):
        old=self.base/'old-checkout'
        link=m.HOME/'.local/share/executable-workflow';link.parent.mkdir(parents=True)
        link.symlink_to(old,target_is_directory=True)  # install link still names the old checkout
        (m.HOME/'.claude').mkdir()
        hook={'type':'command','command':f"python3 {old/'session_hook.py'} Stop"}
        (m.HOME/'.claude/settings.json').write_text(json.dumps({'hooks':{'Stop':[{'hooks':[hook]}]}}))
        m.globals_setup(m.Writer())
        stop=json.dumps(json.loads((m.HOME/'.claude/settings.json').read_text())['hooks']['Stop'])
        self.assertNotIn(str(old/'session_hook.py'),stop)
        self.assertEqual(os.readlink(link),str(m.ROOT))
    def test_moved_checkout_repairs_project_skill_links(self):
        old=self.base/'old-checkout'
        link=m.HOME/'.local/share/executable-workflow';link.parent.mkdir(parents=True)
        link.symlink_to(old,target_is_directory=True)
        stale=self.project/'.claude/skills/example';stale.parent.mkdir(parents=True,exist_ok=True)
        stale.symlink_to(old/'skills/example',target_is_directory=True)  # left by init before the move
        m.globals_setup(m.Writer())
        m.init(self.project,m.Writer())
        self.assertEqual(os.readlink(stale),str(m.HOME/'.local/share/agentic-flow'/'skills/example'))
        self.assertTrue((stale/'SKILL.md').is_file())
    def test_real_folder_at_install_path_is_not_used(self):
        other=m.HOME/'.local/share/agentic-flow';other.mkdir(parents=True)  # unrelated folder
        (m.ROOT/'terminal').mkdir(exist_ok=True)
        (m.ROOT/'terminal/agent-launcher.sh').write_text((SOURCE/'terminal/agent-launcher.sh').read_text())
        m.globals_setup(m.Writer())
        self.assertIn(str(m.ROOT),(m.HOME/'.local/bin/agent').read_text())
        hooks=(m.HOME/'.claude/settings.json').read_text()
        self.assertIn(str(m.ROOT/'session_hook.py'),hooks)
        self.assertNotIn(str(other/'session_hook.py'),hooks)
        self.assertEqual(os.readlink(m.HOME/'.claude/skills/example'),str(m.ROOT/'skills/example'))
        self.assertNotIn(str(other),(m.HOME/'.local/bin/agent').read_text())
    def test_hooks_into_a_real_install_folder_are_kept(self):
        other=m.HOME/'.local/share/agentic-flow';other.mkdir(parents=True)
        (m.HOME/'.claude').mkdir()
        hook={'type':'command','command':f"python3 {other/'session_hook.py'} Stop"}
        (m.HOME/'.claude/settings.json').write_text(json.dumps({'hooks':{'Stop':[{'hooks':[hook]}]}}))
        m.globals_setup(m.Writer())
        self.assertIn(str(other/'session_hook.py'),(m.HOME/'.claude/settings.json').read_text())
    def test_launcher_keeps_shell_characters_in_the_checkout_name(self):
        odd=self.base/'checkout-$PROBE`x`'
        oldroot=m.ROOT;shutil.copytree(oldroot,odd);m.ROOT=odd
        try:
            (m.ROOT/'terminal').mkdir(exist_ok=True)
            (m.ROOT/'terminal/agent-launcher.sh').write_text((SOURCE/'terminal/agent-launcher.sh').read_text())
            (m.HOME/'.local/share/agentic-flow').mkdir(parents=True)  # real folder: launcher points at ROOT
            m.globals_setup(m.Writer())
            script=(m.HOME/'.local/bin/agent').read_text()
            lines=script.splitlines();cut=next(i for i,l in enumerate(lines) if l.startswith('AGENT='))
            head='\n'.join(lines[:cut+1])+'\nprintf %s "$AGENT"\n'
            r=subprocess.run(['sh','-c',head],capture_output=True,text=True,env={'PROBE':'expanded','PATH':os.environ['PATH'],'HOME':str(m.HOME)})
            self.assertEqual(r.stdout,str(odd/'terminal/agent.cjs'))
        finally: m.ROOT=oldroot
    def test_links_into_a_real_install_folder_are_kept(self):
        other=m.HOME/'.local/share/agentic-flow';(other/'skills/example').mkdir(parents=True)
        mine=m.HOME/'.claude/skills/example';mine.parent.mkdir(parents=True)
        mine.symlink_to(other/'skills/example',target_is_directory=True)
        m.globals_setup(m.Writer())
        self.assertEqual(os.readlink(mine),str(other/'skills/example'))
    def test_command_explains_a_moved_checkout(self):
        m.globals_setup(m.Writer())
        (m.HOME/'.local/share/agentic-flow').unlink()
        (m.HOME/'.local/share/agentic-flow').symlink_to(self.base/'gone',target_is_directory=True)
        r=subprocess.run(['sh',str(m.HOME/'.local/bin/executable-workflow'),'globals'],capture_output=True,text=True)
        self.assertEqual(r.returncode,1);self.assertIn('manage.py globals',r.stderr)
    def test_both_command_names_and_both_links_are_installed(self):
        m.globals_setup(m.Writer())
        for name in ('agentic-flow','executable-workflow'):
            self.assertEqual(os.readlink(m.HOME/'.local/share'/name),str(m.ROOT))
            self.assertTrue(os.access(m.HOME/'.local/bin'/name,os.X_OK))
            self.assertIn(str(m.HOME/'.local/share/agentic-flow/manage.py'),(m.HOME/'.local/bin'/name).read_text())
        hooks=(m.HOME/'.claude/settings.json').read_text()
        self.assertIn(str(m.HOME/'.local/share/agentic-flow/session_hook.py'),hooks)
        self.assertNotIn('.local/share/executable-workflow/',hooks)
        self.assertTrue((m.HOME/'.local/state/agentic-flow').is_dir())
        self.assertFalse((m.HOME/'.local/state/executable-workflow').exists())
    def test_a_machine_with_the_earlier_state_folder_keeps_it(self):
        (m.HOME/'.local/state/executable-workflow').mkdir(parents=True)
        m.globals_setup(m.Writer())
        self.assertTrue((m.HOME/'.local/state/executable-workflow/install-roots.json').is_file())
        self.assertFalse((m.HOME/'.local/state/agentic-flow').exists())
    def test_a_folder_of_the_owners_at_the_earlier_link_name_is_left_alone(self):
        other=m.HOME/'.local/share/executable-workflow';other.mkdir(parents=True);(other/'keep').write_text('mine')
        m.globals_setup(m.Writer())
        self.assertTrue(other.is_dir() and not other.is_symlink());self.assertEqual((other/'keep').read_text(),'mine')
        self.assertEqual(os.readlink(m.HOME/'.local/share/agentic-flow'),str(m.ROOT))
    def test_upgrade_moves_hooks_from_the_earlier_link_to_the_new_one(self):
        link=m.HOME/'.local/share/executable-workflow';link.parent.mkdir(parents=True)
        link.symlink_to(m.ROOT,target_is_directory=True)
        (m.HOME/'.claude').mkdir()
        hook={'type':'command','command':f"python3 {link/'session_hook.py'} Stop"}
        (m.HOME/'.claude/settings.json').write_text(json.dumps({'hooks':{'Stop':[{'hooks':[hook]}]}}))
        m.globals_setup(m.Writer())
        stop=[h['command'] for g in json.loads((m.HOME/'.claude/settings.json').read_text())['hooks']['Stop'] for h in g['hooks']]
        self.assertEqual(stop,[f"python3 {m.HOME/'.local/share/agentic-flow/session_hook.py'} Stop"])
        self.assertEqual(os.readlink(link),str(m.ROOT))
    def test_team_review_customization_preserved(self):
        p=self.project/'_bmad/custom/bmad-build-auto.toml';p.parent.mkdir(parents=True)
        p.write_text('[workflow]\non_complete="custom finish"\n[[workflow.review_layers]]\nid="security-team"\ninstruction="custom review"\n')
        m.customize(self.project,'bmad-build-auto',m.Writer())
        d=tomllib.loads(p.read_text())['workflow']
        self.assertEqual(d['on_complete'],'custom finish')
        self.assertIn('security-team',[x['id'] for x in d['review_layers']])
        self.assertEqual(len([x for x in d['review_layers'] if x['id']=='executable-codex-qa']),1)
    def test_valid_toml_formats_survive(self):
        text='[adapter] # keep comment\nname = "claude"\nextra_args = [\n "--old",\n]\n[review]\nenabled=false'
        result=m.set_toml(text,'adapter','extra_args',['--new'])
        result=m.set_toml(result,'review','trigger','always')
        doc=tomllib.loads(result)
        self.assertEqual(doc['adapter']['extra_args'],['--new'])
        self.assertFalse(doc['review']['enabled'])
        self.assertEqual(doc['review']['trigger'],'always')
        self.assertIn('# keep comment',result)
    def test_preserve_effective_developer_without_override(self):
        p=self.project/'.bmad-loop/policy.toml';p.parent.mkdir()
        p.write_text('[adapter]\nname="claude"\n[adapter.dev]\nname="codex"\n')
        m.configure_loop(self.project,m.Writer())
        d=tomllib.loads(p.read_text())
        self.assertEqual(d['adapter']['dev']['name'],'codex')
    def test_preserve_custom_instruction_fallbacks(self):
        (m.HOME/'.codex').mkdir(parents=True)
        p=m.HOME/'.codex/config.toml'
        p.write_text('project_doc_fallback_filenames=["TEAM.md"]\nproject_doc_max_bytes=131072\n')
        m.globals_setup(m.Writer());m.globals_setup(m.Writer())
        d=tomllib.loads(p.read_text())
        self.assertEqual(d['project_doc_fallback_filenames'],['TEAM.md','CLAUDE.md'])
        self.assertEqual(d['project_doc_max_bytes'],131072)
    def test_developer_model_and_profile_preserved(self):
        p=self.project/'.bmad-loop/policy.toml';p.parent.mkdir()
        p.write_text('[adapter]\nname="claude"\nmodel="my-claude"\nextra_args=["--profile","project-tools"]\n[adapter.dev]\nname="codex"\nmodel="my-codex"\nextra_args=["--profile","coding"]\n')
        before=tomllib.loads(p.read_text())['adapter']
        m.configure_loop(self.project,m.Writer())
        after=tomllib.loads(p.read_text())['adapter']
        for key in ['name','model','extra_args','dev']:self.assertEqual(before[key],after[key])
    def test_disabled_qa_cannot_override_mandatory_gate(self):
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        disabled='[workflow]\non_complete="keep"\n[[workflow.review_layers]]\nid="executable-codex-qa"\ninstruction=""\nwhen="false"\n'
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:(root/name).write_text(disabled)
        m.customize(self.project,'bmad-build-auto',m.Writer())
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
            d=tomllib.loads((root/name).read_text())['workflow']
            self.assertEqual(d['on_complete'],'keep')
            gate=[x for x in d['review_layers'] if x['id']=='executable-codex-qa'][0]
            self.assertIn('agentic-flow qa',gate['instruction'])
            self.assertFalse(gate.get('when'))
        second=m.Writer();m.customize(self.project,'bmad-build-auto',second)
        self.assertEqual(second.changes,[])
    def test_hook_paths_are_shell_literals(self):
        p=self.base/'project $(touch not-executed)';p.mkdir()
        m.init(p,m.Writer())
        d=json.loads((p/'.codex/hooks.json').read_text())
        command=d['hooks']['Stop'][0]['hooks'][0]['command']
        self.assertEqual(shlex.split(command),['python3',str(p.resolve()/'.bmad-loop/bmad_loop_hook.py'),'Stop'])
        self.assertIn("'",command)
    def test_legacy_yaml_paths_remain_effective(self):
        core=self.project/'_bmad/core';core.mkdir(parents=True)
        bmm=self.project/'_bmad/bmm';bmm.mkdir()
        (core/'config.yaml').write_text('output_folder: "{project-root}/docs"\nuser_name: Original\n')
        (bmm/'config.yaml').write_text('project_name: OldName\nplanning_artifacts: "{project-root}/docs/plan"\nimplementation_artifacts: "{project-root}/docs/stories"\n')
        state=self.project/'docs/stories/sprint-status.yaml';state.parent.mkdir(parents=True)
        state.write_text('existing-story: in-progress\n')
        m.init(self.project,m.Writer())
        # Exercise the real shared resolver, not only our generated file shape.
        utilspec=importlib.util.spec_from_file_location('fixture_config_utils',SOURCE/'baseline/_bmad/scripts/config_utils.py')
        utils=importlib.util.module_from_spec(utilspec);utilspec.loader.exec_module(utils)
        resolved=utils.load_central_config(self.project)
        self.assertEqual(resolved['core']['output_folder'],'{project-root}/docs')
        self.assertEqual(resolved['core']['user_name'],'Original')
        self.assertEqual(resolved['modules']['bmm']['planning_artifacts'],'{project-root}/docs/plan')
        self.assertEqual(resolved['modules']['bmm']['implementation_artifacts'],'{project-root}/docs/stories')
        self.assertEqual(state.read_text(),'existing-story: in-progress\n')
        second=m.Writer();m.init(self.project,second);self.assertEqual(second.changes,[])



    def test_moved_global_hook_replaces_compatibility_path(self):
        p=self.base/'hooks.json'
        old=str(m.HOME/'.local/share/executable-workflow/session_hook.py')
        p.write_text(json.dumps({'hooks':{'Stop':[{'hooks':[
            {'type':'command','command':'python3 '+old+' Stop'},
            {'type':'command','command':'keep-unrelated-hook'}]}]}}))
        m.merge_hooks(p,'python3 '+str(m.ROOT/'session_hook.py'),m.Writer())
        handlers=[h for group in json.loads(p.read_text())['hooks']['Stop'] for h in group['hooks']]
        self.assertEqual(len(handlers),2)
        self.assertTrue(any(h['command']=='keep-unrelated-hook' for h in handlers))
        self.assertFalse(any(old in h['command'] for h in handlers))

class ProjectSkillsWording(unittest.TestCase):
    # Story 0b: BMAD's skills belong to the project. The workflow's copy is used only where a
    # project has no BMAD skills at all (owner, 2026-12-21).
    OLD='For shared BMAD skills prefer'
    BLOCK="""<!-- executable-workflow:start -->
## Executable workflow adoption — 2026-09-11

Read `{policy}` for the shared development defaults.
This owner-approved adoption supersedes older workflow routing in this file: either
Claude or Codex implements; a fresh Codex/Astra session performs independent QA, with
fresh Claude fallback only on provider unavailability; the work tracker is the status
authority (revised 2026-12-17), and local sprint artifacts hold the plan and the evidence.
Preserve existing in-flight status data, project-specific schemas and writers until
a tested migration; a local status file is a generated mirror of the tracker, never a
second authority.
Keep this project's architecture, commands, account IDs, deployment restrictions,
and documentation source of truth. Humans retain merge and acceptance authority.
Read both AGENTS.md and CLAUDE.md when present. For BMAD skills use the ones installed
in this project (`.claude/skills`, `.agents/skills`) and apply this project's
`_bmad/custom` overrides. Only where the project has no BMAD skills at all, use the
workflow's copy at `{skills}`.
Use `agentic-flow qa <output.json> <prompt>` for independent code review.
When EXECUTABLE_QA_SESSION=1, review directly and never recursively launch QA.
<!-- executable-workflow:end -->"""
    NEW_SENTENCE=("For BMAD skills use the ones installed\nin this project (`.claude/skills`, `.agents/skills`) and apply this project's\n"
                  "`_bmad/custom` overrides. Only where the project has no BMAD skills at all, use the\nworkflow's copy at `{skills}`.")
    OLD_SENTENCE="For shared BMAD skills prefer\n`{skills}` and apply this project's `_bmad/custom` overrides."

    class Capture:
        def __init__(self): self.out={}
        def write(self,path,content): self.out[Path(path)]=content

    def generate(self,path):
        w=self.Capture();m.instructions(Path(path),w);return w.out[Path(path)]

    def block(self,path):
        return self.BLOCK.format(policy=m.shared('POLICY.md',Path(path)),skills=m.shared('skills',Path(path)))

    def old_block(self,path):
        skills=m.shared('skills',Path(path))
        old=self.block(path).replace(self.NEW_SENTENCE.format(skills=skills),self.OLD_SENTENCE.format(skills=skills))
        self.assertIn(self.OLD,old)
        return old

    def test_empty_file_gets_exactly_the_block(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'AGENTS.md'
            self.assertEqual(self.generate(p),self.block(p)+'\n')
            self.assertIn('`'+str(m.ROOT/'skills')+'`',self.block(p))

    def test_old_block_is_replaced_once_and_surroundings_kept_as_before(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'CLAUDE.md'
            p.write_text('# Mine\n\nabove\n\n'+self.old_block(p)+'\n\nbelow\n')
            out=self.generate(p)
            self.assertEqual(out,'# Mine\n\nabove\n\n'+self.block(p)+'\n\nbelow\n')
            self.assertEqual(out.count(m.START),1);self.assertNotIn(self.OLD,out)
            p.write_text(out)
            self.assertEqual(self.generate(p),out)  # a second run changes nothing

    def test_only_the_skills_sentence_differs_from_the_previous_block(self):
        # The block as it was before this story, with its skills sentence swapped, is the block now.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'AGENTS.md';skills=m.shared('skills',p)
            before=self.old_block(p)
            self.assertEqual(before.replace(self.OLD_SENTENCE.format(skills=skills),self.NEW_SENTENCE.format(skills=skills)),
                             self.generate(p).rstrip('\n'))

    def test_this_repositorys_own_copies_match_what_is_generated(self):
        for name in ('AGENTS.md','CLAUDE.md'):
            p=SOURCE/name
            self.assertEqual(self.generate(p),p.read_text(),name)
            self.assertIn("workflow's copy at `skills`.",p.read_text())

    def test_policy_skill_and_readme_say_the_projects_own_skills(self):
        flat=lambda name:' '.join((SOURCE/name).read_text().split())
        policy=flat('POLICY.md')
        self.assertIn("Use the BMAD skills installed in the project, and treat that set as complete. Only where a project has no BMAD skills at all (for example a folder not yet set up), use the workflow's own copy: ~/.local/share/agentic-flow/skills, or the plugin's skills in a cloud session. Retain project customizations from _bmad/custom.",policy)
        self.assertNotIn('shared skill baseline',policy)
        skill=flat('skills/agentic-flow/SKILL.md')
        self.assertIn("Use the BMAD skills installed in the target project (`.claude/skills`, `.agents/skills`) and treat that set as complete; only where the project has no BMAD skills at all, use the copy beside this skill. Resolve project-root to the actual target, never to the shared skill directory.",skill)
        self.assertNotIn('shared BMAD skill baseline',skill)
        readme=flat('README.md')
        self.assertIn("Each project carries its own BMAD skills; the workflow's copy is the fallback for a project that has none.",readme)
        self.assertNotIn('shared skill library is discoverable',readme)


class Portability(unittest.TestCase):
    def test_estate_paths_are_relative_to_the_code_root(self):
        self.assertEqual(m.estate_path('clients/a'),m.CODE_ROOT/'clients/a')
        self.assertEqual(m.estate_path('/abs/p'),Path('/abs/p'))
        self.assertEqual(m.estate_path('~/x'),Path.home()/'x')
        listed=json.loads((SOURCE/'projects.json').read_text())
        self.assertFalse(any(Path(item['path']).is_absolute() for item in listed))

    def test_instructions_inside_the_repo_use_relative_paths(self):
        self.assertEqual(m.shared('POLICY.md',m.ROOT/'AGENTS.md'),'POLICY.md')
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(m.shared('POLICY.md',Path(d)/'CLAUDE.md'),str(m.ROOT/'POLICY.md'))

    def test_instructions_reached_through_a_link_still_point_inside_the_repo(self):
        with tempfile.TemporaryDirectory() as d:
            link=Path(d)/'install';link.symlink_to(m.ROOT,target_is_directory=True)
            self.assertEqual(m.shared('POLICY.md',link/'AGENTS.md'),'POLICY.md')

    def test_install_link_follows_a_moved_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            link=Path(d)/'install';link.symlink_to(Path(d)/'old-checkout',target_is_directory=True)
            w=m.Writer();m.point_install_link(link,w)
            self.assertEqual(link.resolve(),m.ROOT)
            m.point_install_link(link,w)
            self.assertEqual(len(w.changes),1)

    def test_only_hooks_from_a_recorded_checkout_are_replaced(self):
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'old-workflow'
            roots={old}
            # Ours: written from a recorded checkout, even after that checkout is gone.
            self.assertTrue(m.stale_workflow_hook(f"python3 {old/'session_hook.py'} SessionStart",roots))
            # The user's: same file name, folder never recorded, script missing for now. Kept.
            self.assertFalse(m.stale_workflow_hook(f"python3 {Path(d)/'owner/custom/session_hook.py'} Stop",roots))
            self.assertFalse(m.stale_workflow_hook('keep-unrelated-hook',roots))

    def test_only_skill_links_from_a_recorded_checkout_are_repointed(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);roots={d/'old'}
            target=d/'install/skills/x';target.mkdir(parents=True)
            ours=d/'ours';ours.symlink_to(d/'old/skills/x',target_is_directory=True)
            theirs=d/'theirs';theirs.symlink_to(d/'owner/skills/x',target_is_directory=True)
            owned=d/'owned';owned.mkdir()
            w=m.Writer()
            for link in (ours,theirs,owned): m.own_link(link,target,w,roots)
            self.assertEqual(os.readlink(ours),str(target))
            self.assertEqual(os.readlink(theirs),str(d/'owner/skills/x'))  # user's dangling link kept
            escape=d/'escape';escape.symlink_to(d/'old/../owner/skills/y',target_is_directory=True)
            m.own_link(escape,target,w,roots)
            self.assertEqual(os.readlink(escape),str(d/'old/../owner/skills/y'))  # .. out of the checkout: kept
            self.assertFalse(owned.is_symlink())

    def test_user_link_reaching_the_same_skill_is_kept(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);roots={d/'checkout'}
            target=d/'install/skills/x';target.mkdir(parents=True)
            via=d/'custom-skills';via.symlink_to(d/'install/skills',target_is_directory=True)
            mine=d/'mine';mine.symlink_to(via/'x',target_is_directory=True)  # resolves to the same skill
            m.own_link(mine,target,m.Writer(),roots)
            self.assertEqual(os.readlink(mine),str(via/'x'))

    def test_global_links_and_wrapper_go_through_the_install_link(self):
        text=(SOURCE/'manage.py').read_text()
        body=text[text.index('def globals_setup'):text.index('def main')]
        self.assertNotIn("writer.link(HOME/'.agents/skills'/source.name,source)",body)
        self.assertIn("install/'manage.py'",body)

    def test_launchers_do_not_assume_the_checkout_folder(self):
        for name in ['terminal/agent-launcher.sh','terminal/startup.zsh']:
            self.assertNotIn('$HOME/code/executable-workflow',(SOURCE/name).read_text())

    def test_no_machine_specific_home_paths_are_tracked(self):
        import subprocess
        home=str(Path.home())
        # A home folder such as /root is one short word that ordinary text also holds (`{project-root}/root`,
        # `/root` in examples), so it identifies no machine: only a home under /Users or /home is searched for.
        if len(Path(home).parts)<3: self.skipTest(f'{home} is not a personal home folder')
        found=subprocess.run(['git','grep','-l','-I','-F',home],cwd=SOURCE,capture_output=True,text=True).stdout.split()
        self.assertEqual(found,[])

# ---- Story 0d1: `skills check` (read-only) and `init` in a project that owns its BMAD skills ----
import contextlib
import hashlib
import io
import stat
import sys
from unittest import mock

def _git_settled(project):
    # Since git 2.47 a commit may leave maintenance running in the background for a moment (macOS runners
    # show it). It holds a lock file; a before-and-after comparison must start after it has finished.
    import time
    for _ in range(200):
        locks=[p for p in Path(project).rglob('maintenance.lock')]+[p for p in Path(project).rglob('gc.pid')]
        if not locks: return
        time.sleep(0.05)

def _snapshot(top):
    # Names, kinds, modes, link texts and bytes of everything under top, following no link.
    out={}
    top=str(top)
    if not os.path.lexists(top): return out
    if os.path.islink(top) or not os.path.isdir(top): return {'.':('link',os.readlink(top)) if os.path.islink(top) else ('file',)}
    stack=[top]
    while stack:
        folder=stack.pop()
        for name in os.listdir(folder):
            path=os.path.join(folder,name);rel=os.path.relpath(path,top);st=os.lstat(path)
            if stat.S_ISLNK(st.st_mode): out[rel]=('link',os.readlink(path))
            elif stat.S_ISDIR(st.st_mode): out[rel]=('dir',stat.S_IMODE(st.st_mode));stack.append(path)
            elif stat.S_ISREG(st.st_mode):
                with open(path,'rb') as handle: out[rel]=('file',stat.S_IMODE(st.st_mode),hashlib.sha256(handle.read()).hexdigest())
            else: out[rel]=('special',)
    return out

def _admin(gitdir):
    # The git administrative area: every file's name, size and modification time, and the index bytes.
    out={};stack=[str(gitdir)]
    while stack:
        folder=stack.pop()
        for name in os.listdir(folder):
            path=os.path.join(folder,name);st=os.lstat(path);rel=os.path.relpath(path,gitdir)
            if stat.S_ISDIR(st.st_mode): stack.append(path);continue
            out[rel]=(st.st_size,st.st_mtime_ns)
            if name=='index':
                with open(path,'rb') as handle: out['bytes:'+rel]=hashlib.sha256(handle.read()).hexdigest()
    return out

class SkillsCase(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(os.path.realpath(self.tmp.name))
        self.oldroot,self.oldhome=m.ROOT,m.HOME
        m.ROOT=self.base/'wf';m.HOME=self.base/'home';m.HOME.mkdir()
        (m.ROOT/'baseline/_bmad').mkdir(parents=True)
        (m.ROOT/'baseline/_bmad/config.toml').write_text('[core]\nproject_name="executable-os"\n')
        (m.ROOT/'relay.py').write_text('# relay\n')
        (self.base/'THIRD_PARTY_NOTICES.md').write_text('# Notices\n\n## Other (MIT)\n\nx\n\n## BMAD Method and its modules (MIT)\n\nCopyright BMAD.\nPermission text.\n\n## Later (MIT)\n\ny\n')
        for name in ('bmad-a','bmad-b','agentic-flow','executable-workflow'): self.skill(m.ROOT/'skills'/name)
        self.project=self.base/'project with spaces';self.project.mkdir()
        empty=self.base/'gitconfig';empty.write_text('')
        env={'GIT_CONFIG_GLOBAL':str(empty),'GIT_CONFIG_SYSTEM':str(empty),'HOME':str(m.HOME),
             'XDG_CONFIG_HOME':str(self.base/'xdg'),'GIT_AUTHOR_NAME':'t','GIT_AUTHOR_EMAIL':'t@example.invalid',
             'GIT_COMMITTER_NAME':'t','GIT_COMMITTER_EMAIL':'t@example.invalid'}
        self.env=mock.patch.dict(os.environ,env);self.env.start()
        for name in list(os.environ):   # the caller's git settings and overrides stay out of the fixtures
            if name.startswith('GIT_') and name not in env: del os.environ[name]
    def tearDown(self):
        self.env.stop();m.ROOT,m.HOME=self.oldroot,self.oldhome
        for folder,dirs,_ in os.walk(self.base):
            for name in dirs:
                with contextlib.suppress(OSError): os.chmod(Path(folder)/name,0o755)
        self.tmp.cleanup()
    # fixtures
    def skill(self,path,text='skill\n'):
        path=Path(path);(path/'scripts').mkdir(parents=True);(path/'resources').mkdir()
        (path/'SKILL.md').write_text(f'---\nname: {path.name}\n---\n{text}')
        (path/'scripts/run.sh').write_text('#!/bin/sh\n');(path/'scripts/run.sh').chmod(0o755)
        (path/'resources/r1.md').write_text('one\n')
        return path
    def real(self,folder,name,project=None,**kw): return self.skill((project or self.project)/folder/name,**kw)
    def link(self,folder,name,text,project=None):
        path=(project or self.project)/folder/name;path.parent.mkdir(parents=True,exist_ok=True);os.symlink(text,path);return path
    def pair(self,name,real_in='.agents/skills',project=None):
        other='.claude/skills' if real_in=='.agents/skills' else '.agents/skills'
        return self.link(other,name,f'../../{real_in}/{name}',project)
    def git(self,*args,cwd=None,check=True):
        return subprocess.run(['git',*args],cwd=cwd or self.project,capture_output=True,text=True,check=check)
    def commit(self,cwd=None,message='c'):
        self.git('add','-A',cwd=cwd);self.git('commit','-q','-m',message,cwd=cwd)
    def healthy(self,project=None,names=('bmad-a','bmad-b'),repo=True):
        # The BMAD 7 layout: real entries in .agents/skills, a paired link for each in .claude/skills, _bmad committed.
        project=project or self.project
        for name in names: self.real('.agents/skills',name,project);self.pair(name,project=project)
        (project/'_bmad').mkdir(exist_ok=True);(project/'_bmad/config.toml').write_text('[core]\n')
        if repo: self.git('init','-q',cwd=project);self.commit(project)
        return project
    # the check, with the proof that it wrote nothing
    def check(self,project=None,admin=None,expect=None):
        project=Path(project or self.project)
        admin=admin or ([project/'.git'] if (project/'.git').is_dir() else [])
        tracked=None
        for folder in m.SKILL_FOLDERS if admin else ():
            for name in (os.listdir(project/folder) if os.path.isdir(project/folder) else []):
                doc=project/folder/name/'SKILL.md'
                if os.path.isfile(doc) and not os.path.islink(project/folder/name): tracked=tracked or doc
        if tracked: os.utime(tracked)   # stale stat data: a status-based check would rewrite the index here
        _git_settled(project)
        before=(_snapshot(project),[_admin(a) for a in admin],os.path.lexists(m.ROOT/'backups'))
        report=m.skills_report(project)
        out=io.StringIO()
        with contextlib.redirect_stdout(out): code=m.skills_check(project)
        self.assertEqual(before,(_snapshot(project),[_admin(a) for a in admin],os.path.lexists(m.ROOT/'backups')))
        self.assertNotIn('"changes"',out.getvalue())
        self.output=out.getvalue()
        if 'refused' in report: self.assertEqual(code,3)
        else: self.assertEqual(code,1 if report['reasons'] else 0)
        if expect is not None: self.assertEqual(report.get('reasons'),expect,self.output)
        return report
    def command(self,*args,project=None,admin=None,timeout=60,pythonpath=None):
        # The command as a user runs it, in its own process, with a time limit and the same no-write proof.
        project=Path(project or self.project)
        admin=admin or ([project/'.git'] if os.path.isdir(project/'.git') else [])
        _git_settled(project)
        before=(_snapshot(project),[_admin(a) for a in admin],_snapshot(SOURCE/'backups'))
        env=self.child_env()
        if pythonpath: env['PYTHONPATH']=str(pythonpath)
        run=subprocess.run([sys.executable,*args],capture_output=True,text=True,timeout=timeout,env=env)
        self.assertEqual(before,(_snapshot(project),[_admin(a) for a in admin],_snapshot(SOURCE/'backups')),run.stdout+run.stderr)
        self.assertNotIn('"changes"',run.stdout+run.stderr);self.assertNotIn('Traceback',run.stdout+run.stderr)
        return run
    def child_env(self,packages=True):
        env=dict(os.environ,AGENTIC_FLOW_CONFIG=str(self.base/'afp-config.json'))
        if packages:
            import tomlkit,yaml
            env['PYTHONPATH']=os.pathsep.join({str(Path(mod.__file__).parents[1]) for mod in (tomlkit,yaml)})
        else: env.pop('PYTHONPATH',None)
        return env
    def reasons(self,*codes,**kw):
        report=self.check(**kw)
        for code in codes: self.assertIn(code,report['reasons'],self.output)
        return report

class SkillsRefusals(SkillsCase):
    def test_not_a_folder_home_and_install_root_are_refused(self):
        for target in (self.base/'missing',m.HOME,m.ROOT,m.ROOT/'skills'):
            self.assertIn('refused',self.check(target))
        alias=self.base/'home-alias';alias.symlink_to(m.HOME,target_is_directory=True)
        self.assertIn('refused',self.check(alias))
        former=self.base/'former';(former/'inside').mkdir(parents=True)
        (m.HOME/'.local/state/agentic-flow').mkdir(parents=True)
        (m.HOME/'.local/state/agentic-flow/install-roots.json').write_text(json.dumps([str(former)]))
        self.assertIn('refused',self.check(former/'inside'))
    def test_each_skill_folder_as_a_link_a_dangling_link_or_a_file_is_refused(self):
        for rel in m.SKILL_PARENTS:
            for state in ('link','dangling','file'):
                project=self.base/f'p-{rel.replace("/","-")}-{state}';project.mkdir()
                path=project/rel;path.parent.mkdir(parents=True,exist_ok=True)
                if state=='file': path.write_text('x')
                else:
                    target=self.base/f't-{project.name}'
                    if state=='link': target.mkdir()
                    path.symlink_to(target,target_is_directory=True)
                report=self.check(project)
                self.assertIn(rel,report['refused'],(rel,state))
    def test_a_path_through_a_missing_folder_is_refused(self):
        self.healthy()
        asked=Path(str(self.project)+'/missing/..')      # realpath alone would make this the project
        self.assertEqual(os.path.realpath(asked),str(self.project))
        report=self.check(asked);self.assertIn('is not a folder',report['refused'])
    def test_a_refusal_prints_one_reason_and_no_report(self):
        self.check(self.base/'missing')
        self.assertEqual(len(self.output.strip().splitlines()),1);self.assertNotIn('Skills in',self.output)

class SkillsClassification(SkillsCase):
    def test_every_kind_of_entry(self):
        P=self.project;c='.claude/skills';a='.agents/skills'
        install=m.HOME/'.local/share/agentic-flow';install.parent.mkdir(parents=True);install.symlink_to(m.ROOT,target_is_directory=True)
        former=self.base/'gone-checkout'
        (m.HOME/'.local/state/agentic-flow').mkdir(parents=True)
        (m.HOME/'.local/state/agentic-flow/install-roots.json').write_text(json.dumps([str(former)]))
        self.real(a,'bmad-a');self.pair('bmad-a')                                   # real + paired
        self.real(a,'round');self.link(c,'round',f'../../../{P.name}/{a}/round')     # leaves the project and returns
        self.real(a,'third');(P/'via').mkdir();os.symlink(str(P/a/'third'),P/'via/third')
        self.link(c,'third','../../via/third')                                       # through a third folder
        self.link(a,'chain',str(self.base/'elsewhere'));self.link(c,'chain',f'../../{a}/chain')  # twin is a link
        self.link(c,'i-stable',str(install/'skills/bmad-a'))
        self.link(c,'i-former',str(former/'skills/x'))
        self.link(c,'i-dangling',str(m.ROOT/'skills/nope'))
        self.link(c,'i-relative',os.path.relpath(m.ROOT/'skills/bmad-a',P/c))
        self.real(c,'mine');self.link(a,'mine',str(P/c/'mine'))                      # what manage.py:410 makes
        self.link(a,'othername',str(P/c/'mine'))
        self.link(c,'foreign',str(self.base/'elsewhere'))
        self.link(c,'dangling','../nowhere')
        self.link(c,'cycle','cycle')
        (P/c/'nodoc').mkdir()
        (P/c/'linkdoc').mkdir();os.symlink('../mine/SKILL.md',P/c/'linkdoc/SKILL.md')
        self.link(c,'escape',str(m.ROOT)+'/../owner/skills/y')                       # .. out of a root
        via=self.base/'custom';via.symlink_to(m.ROOT/'skills',target_is_directory=True)
        self.link(c,'indirect',str(via/'bmad-a'))                                    # reaches the same skill another way
        (P/c/'README.md').write_text('notes\n');(P/c/'.DS_Store').write_text('x');(P/c/'__pycache__').mkdir()
        (P/m.OWN_MARKER).write_text('[]')
        report=self.check()
        got={f:{n:k for k,names in report['folders'][f]['entries'].items() for n in names} for f in m.SKILL_FOLDERS}
        self.assertEqual(got[c],{'bmad-a':'paired','round':'obstruction','third':'obstruction','chain':'obstruction',
            'i-stable':'installer-link','i-former':'installer-link','i-dangling':'installer-link','i-relative':'installer-link',
            'mine':'real','foreign':'obstruction','dangling':'obstruction','cycle':'obstruction','nodoc':'obstruction',
            'linkdoc':'obstruction','escape':'obstruction','indirect':'obstruction'})
        self.assertEqual(got[a],{'bmad-a':'real','round':'real','third':'real','chain':'obstruction',
            'mine':'in-project-absolute-link','othername':'obstruction'})
        self.assertEqual(report['folders'][c]['occupied'],['README.md'])
        self.assertEqual(report['folders'][a]['occupied'],[])          # the marker is not a taken name
        self.assertEqual(report['folders'][c]['counts']['installer-link'],4)
        self.assertTrue(report['marker'])
        self.assertIn('    paired: bmad-a\n',self.output);self.assertIn('    real: mine\n',self.output)
        self.assertIn('    real: bmad-a, round, third\n',self.output)
    def test_cache_names_are_files_or_pycache_folders_only(self):
        self.healthy(repo=False);c='.claude/skills'
        (self.project/c/'odd.pyc').mkdir();(self.project/c/'__pycache__').mkdir()
        report=self.reasons('obstruction')
        self.assertEqual(report['folders'][c]['entries']['obstruction'],['odd.pyc'])
    def test_plain_files_take_their_name_unless_they_are_cache_files(self):
        self.healthy(repo=False);c='.claude/skills'
        for name in ('bmad-x.pyc','.DS_Store','.notes','notes.txt'): (self.project/c/name).write_text('x')
        self.assertEqual(self.check()['folders'][c]['occupied'],['.notes','notes.txt'])
    def test_a_link_named_like_a_cache_file_is_an_entry(self):
        self.healthy(repo=False);self.real('.agents/skills','bmad-example.pyc');self.pair('bmad-example.pyc')
        report=self.check()
        self.assertIn('bmad-example.pyc',report['folders']['.claude/skills']['entries']['paired'])
        self.assertIn('bmad-example.pyc',report['folders']['.agents/skills']['entries']['real'])
    def test_one_unreadable_folder_or_entry_does_not_erase_the_rest(self):
        self.real('.claude/skills','bmad-a');self.real('.agents/skills','bmad-b');real_scan=os.scandir
        def scan(path):
            if str(path).endswith('.agents/skills'): raise PermissionError(13,'Permission denied')
            return real_scan(path)
        with mock.patch.object(m.os,'scandir',scan): report=self.reasons('inspection-failed')
        self.assertEqual(report['folders']['.claude/skills']['entries']['real'],['bmad-a'])
        self.assertTrue(report['owns']);self.assertNotIn('no-bmad-skill',report['reasons'])
        self.assertTrue(any(e.startswith('.agents/skills: ') for e in report['inspection_errors']))
        target=m.link_target;self.link('.claude/skills','bad','x')
        def unreadable(path):
            if str(path).endswith('/bad'): raise PermissionError(13,'Permission denied')
            return target(path)
        with mock.patch.object(m,'link_target',unreadable): report=self.reasons('inspection-failed')
        self.assertEqual(report['folders']['.claude/skills']['entries']['real'],['bmad-a'])
        self.assertIn('.claude/skills/bad: Permission denied',report['inspection_errors'])
        self.assertIn('could not be read',self.output)
    def test_lists_are_complete_in_the_report_and_shortened_only_in_print(self):
        for i in range(12): self.link('.claude/skills',f'bmad-n{i:02d}',str(m.ROOT/'skills/bmad-a'))
        report=self.check()
        self.assertEqual(len(report['folders']['.claude/skills']['entries']['installer-link']),12)
        self.assertIn('installer-link: 12: bmad-n00, bmad-n01',self.output);self.assertNotIn('bmad-n10',self.output)
        self.assertIn('bmad-n09, ...',self.output)
    def test_real_copies_that_differ_are_named_by_what_differs(self):
        changes={'same':None,'bytes':lambda p:(p/'resources/r1.md').write_text('two\n'),
                 'fileset':lambda p:(p/'extra.md').write_text('x'),'mode':lambda p:(p/'scripts/run.sh').chmod(0o644),
                 'linktext':lambda p:(os.remove(p/'ln'),os.symlink('resources',p/'ln'))}
        for name,change in changes.items():
            for folder in m.SKILL_FOLDERS:
                path=self.real(folder,'bmad-'+name);os.symlink('scripts',path/'ln')
                (path/'__pycache__').mkdir();(path/'__pycache__/x.pyc').write_text(folder)   # caches never count
            if change: change(self.project/'.agents/skills'/('bmad-'+name))
        report=self.reasons('differs')
        self.assertEqual(report['differs'],['bmad-bytes','bmad-fileset','bmad-linktext','bmad-mode'])
    def test_links_inside_a_skill_that_point_outside_it(self):
        top=self.healthy(names=('bmad-a',),repo=False)/'.agents/skills/bmad-a'
        (self.base/'secret').mkdir()
        os.symlink('resources/r1.md',top/'inside')                       # stays inside: fine
        os.symlink('resources/missing',top/'dangling-inside')            # dangling, inside: fine
        os.symlink(str(top/'SKILL.md'),top/'absolute')                   # absolute, even to itself
        os.symlink('../../../../secret',top/'lexical')
        os.symlink('.',top/'d');(top.parent/'README.md').write_text('beside the skill\n')
        os.symlink('d/../README.md',top/'resolved')                      # reads as inside, lands beside the skill
        os.symlink('d/../missing',top/'gone')                            # the same, and its target does not exist
        os.symlink('loop',top/'loop')
        for name in ('resolved','gone'):   # by their text alone these two stay inside the skill
            self.assertTrue(m._inside(os.path.normpath(top/os.readlink(top/name)),[top]))
        report=self.reasons('nested-outside-link')
        self.assertEqual(report['nested_outside_links'],[f'.agents/skills/bmad-a/{n}' for n in ('absolute','gone','lexical','loop','resolved')])

class SkillsCommitted(SkillsCase):
    S='.agents/skills/bmad-a'
    def paths(self,report,key): return report['git'][key]
    def changed(self,report): return [c['path'] for c in report['git']['changed']]
    def test_healthy_project_passes_also_with_caches_and_a_committed_readme(self):
        P=self.healthy()
        (P/'.claude/skills/README.md').write_text('notes\n');self.commit()
        (P/self.S/'__pycache__').mkdir();(P/self.S/'__pycache__/x.pyc').write_text('x')
        (P/'.agents/skills/__pycache__').mkdir();(P/'.agents/skills/.DS_Store').write_text('x');(P/self.S/'.DS_Store').write_text('x')
        self.check(expect=[])
        (P/'.gitignore').write_text('__pycache__/\n');self.check(expect=[])
        self.assertIn('committed and complete',self.output)
    def test_a_folder_named_like_a_cache_file_is_not_left_out(self):
        P=self.healthy();(P/self.S/'resources/data.pyc').mkdir();(P/self.S/'resources/data.pyc/schema.json').write_text('{}')
        (P/self.S/'.DS_Store').mkdir();(P/self.S/'.DS_Store/kept').write_text('x')
        self.assertEqual(self.paths(self.check(expect=['uncommitted']),'uncommitted'),[self.S+'/.DS_Store/kept',self.S+'/resources/data.pyc/schema.json'])
    def test_the_folder_judged_is_the_one_the_path_resolves_to(self):
        P=self.healthy();other=self.base/'other';(other/'child').mkdir(parents=True)
        os.symlink(other/'child',P/'alias')
        asked=Path(str(P)+'/alias/..')            # collapsed as text this is P; to the system it is `other`
        self.assertEqual(os.path.abspath(asked),str(P))
        report=self.check(asked,admin=[P/'.git'])
        self.assertEqual(report['project'],str(other));self.assertIn('no-bmad-skill',report['reasons'])
    def test_a_pipe_in_place_of_a_file_is_reported_and_never_opened(self):
        # Run in its own process with a time limit: opening the pipe would block for ever.
        P=self.healthy();os.remove(P/self.S/'resources/r1.md');os.mkfifo(P/self.S/'resources/r1.md')
        run=self.command(str(SOURCE/'manage.py'),'skills','check',str(P),timeout=30)
        self.assertEqual(run.returncode,1,run.stdout+run.stderr)
        self.assertIn(self.S+'/resources/r1.md: not a regular file',run.stdout);self.assertIn('inspection-failed',run.stdout)
        self.real('.claude/skills','bmad-two');self.real('.agents/skills','bmad-two');os.mkfifo(P/'.claude/skills/bmad-two/pipe')
        run=self.command(str(SOURCE/'manage.py'),'skills','check',str(P),timeout=30)
        self.assertIn('.claude/skills/bmad-two/pipe: not a regular file',run.stdout);self.assertIn('differs',run.stdout)
    def test_a_link_named_like_a_cache_file_is_compared_like_any_other(self):
        P=self.healthy();self.real('.agents/skills','bmad-example.pyc');self.commit()
        self.pair('bmad-example.pyc')                                  # the link exists on disk only
        self.assertEqual(self.paths(self.check(expect=['uncommitted']),'uncommitted'),['.claude/skills/bmad-example.pyc'])
        self.commit();self.check(expect=[]);os.remove(P/'.claude/skills/bmad-example.pyc')
        report=self.check();self.assertIn('.claude/skills/bmad-example.pyc',self.changed(report))
    def test_another_repository_named_by_the_environment_is_not_consulted(self):
        other=self.base/'other';other.mkdir();self.healthy(other)       # the same files, committed, on the same branch
        P=self.project;self.healthy(repo=False);self.git('init','-q')
        self.git('add','_bmad');self.git('commit','-q','-m','only _bmad')    # the skills here are not committed
        for name,value in (('GIT_COMMON_DIR',other/'.git'),('GIT_DIR',other/'.git'),('GIT_OBJECT_DIRECTORY',other/'.git/objects')):
            with mock.patch.dict(os.environ,{name:str(value)}):
                self.check(P,admin=[P/'.git',other/'.git'],expect=['uncommitted'])   # neither repository is touched
                self.assertIn('not ready (uncommitted)',self.output)
    def test_tracing_asked_for_by_the_environment_writes_nothing(self):
        P=self.healthy()
        traces={'GIT_TRACE':P/'trace.log','GIT_TRACE2':P/'.git/trace2.log','GIT_TRACE2_EVENT':P/'.git/trace2.json','GIT_TRACE2_PERF':P/'perf.log',
                'GIT_TRACE_SETUP':P/'setup.log'}
        with mock.patch.dict(os.environ,{k:str(v) for k,v in traces.items()}):
            self.check(expect=[])       # the helper compares the project and its .git before and after
        for path in traces.values(): self.assertFalse(path.exists(),path)
        # Tracing can also be asked for in the user's git configuration; the check switches it off outright.
        target=self.base/'trace2-from-config.json'
        Path(os.environ['GIT_CONFIG_GLOBAL']).write_text(f'[trace2]\n\teventTarget = {target}\n')
        self.git('rev-parse','HEAD');self.assertTrue(target.exists());target.unlink()   # the control: git, left alone, writes it
        self.check(expect=[]);self.assertFalse(target.exists())
    def test_git_reads_only_the_configuration_files_the_caller_named_and_speaks_plainly(self):
        P=self.healthy();seen=[];run=subprocess.run
        def spy(command,**kw):
            if command[0]=='git': seen.append(kw['env'])
            return run(command,**kw)
        with mock.patch.dict(os.environ,{'LANGUAGE':'de','LC_MESSAGES':'de_DE.UTF-8','GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'core.fileMode','GIT_CONFIG_VALUE_0':'false'}):
            with mock.patch.object(m.subprocess,'run',spy): self.check(expect=[])
        self.assertTrue(seen)
        for env in seen:
            self.assertEqual(env['GIT_CONFIG_GLOBAL'],os.environ['GIT_CONFIG_GLOBAL']);self.assertEqual(env['GIT_CONFIG_SYSTEM'],os.environ['GIT_CONFIG_SYSTEM'])
            self.assertEqual(env['LC_ALL'],'C');self.assertNotIn('LANGUAGE',env);self.assertNotIn('LC_MESSAGES',env)
            self.assertEqual({k for k in env if k.startswith('GIT_CONFIG')},{'GIT_CONFIG_GLOBAL','GIT_CONFIG_SYSTEM'})
        loose=self.base/'not-a-repo';self.healthy(loose,repo=False) if loose.mkdir() is None else None
        with mock.patch.dict(os.environ,{'LANGUAGE':'de','LC_ALL':'de_DE.UTF-8'}): self.check(loose,expect=['not-a-repository'])
    def test_a_failed_listing_says_nothing_about_bmad(self):
        P=self.healthy();real=m._git
        def broken(project,*args,**kw):
            if args[0]=='ls-tree': return subprocess.CompletedProcess(args,128,b'',b'fatal: could not list the tree')
            return real(project,*args,**kw)
        with mock.patch.object(m,'_git',broken): report=self.check(expect=['git-failed'])
        self.assertIsNone(report['git']['bmad_committed']);self.assertNotIn('_bmad',self.output)
    def test_committed_link_named_skill_md_replaced_by_a_file_with_the_same_bytes(self):
        P=self.healthy();doc=P/self.S/'SKILL.md';text='resources/r1.md'
        os.remove(doc);os.symlink(text,doc);self.commit()                 # committed as a link: the entry is no skill
        self.assertIn('bmad-a',self.check()['folders']['.agents/skills']['entries']['obstruction'])
        os.remove(doc);doc.write_text(text)                               # on disk a regular file, now a real skill
        self.assertEqual(m._blob_id(text.encode(),40),self.git('rev-parse','HEAD:'+self.S+'/SKILL.md').stdout.strip())
        report=self.check();self.assertIn('bmad-a',report['folders']['.agents/skills']['entries']['real'])
        self.assertEqual(report['reasons'],['changed']);self.assertEqual(self.changed(report),[self.S+'/SKILL.md'])
    def test_a_committed_blob_missing_from_the_object_store_is_a_git_failure(self):
        P=self.healthy();oid=self.git('rev-parse','HEAD:'+self.S+'/SKILL.md').stdout.strip()
        os.remove(P/'.git/objects'/oid[:2]/oid[2:])                    # the file on disk still has that id
        self.assertEqual(m._blob_id((P/self.S/'SKILL.md').read_bytes(),40),oid)
        self.check(expect=['git-failed']);self.assertIn('cannot be read',self.output)
    def test_an_unreadable_file_that_is_not_committed_is_also_an_inspection_failure(self):
        P=self.healthy();(P/self.S/'new.md').write_text('x');(P/'.gitignore').write_text('*.secret\n');(P/self.S/'k.secret').write_text('x')
        access=os.access
        def denied(path,mode,**kw): return False if str(path).endswith(('new.md','k.secret')) else access(path,mode,**kw)
        with mock.patch.object(m.os,'access',denied): report=self.check(expect=['uncommitted','ignored','inspection-failed'])
        self.assertEqual(report['inspection_errors'],[self.S+'/k.secret: cannot be read',self.S+'/new.md: cannot be read'])
    def test_a_link_named_git_inside_a_skill_is_a_link_not_a_repository(self):
        P=self.healthy();(self.base/'elsewhere.git').mkdir();os.symlink(str(self.base/'elsewhere.git'),P/self.S/'.git')
        report=self.reasons('nested-outside-link','uncommitted')
        self.assertEqual(report['nested_outside_links'],[self.S+'/.git']);self.assertEqual(report['nested_repositories'],[])
        self.assertEqual(self.paths(report,'uncommitted'),[self.S+'/.git'])
    def test_the_command_writes_no_bytecode_for_packages_that_live_in_the_project(self):
        # The workflow's own packages, without caches, inside the project being checked (a virtual environment there).
        import tomlkit,yaml
        P=self.healthy();site=P/'venv/site';skip=shutil.ignore_patterns('__pycache__','*.pyc')
        for module in (tomlkit,yaml): shutil.copytree(Path(module.__file__).parent,site/Path(module.__file__).parent.name,ignore=skip)
        (P/'.gitignore').write_text('venv/\n');self.commit()
        run=self.command(str(SOURCE/'manage.py'),'skills','check',str(P),pythonpath=site)   # compares the whole project before and after
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)
        self.assertEqual([str(p) for p in site.rglob('__pycache__')],[])
    def test_an_unlistable_folder_hides_only_itself(self):
        P=self.healthy();(P/'.agents/skills/bmad-b/loose.md').write_text('x');real_scan=os.scandir
        def scan(path):
            if str(path).endswith('bmad-a/resources'): raise PermissionError(13,'Permission denied')
            return real_scan(path)
        with mock.patch.object(m.os,'scandir',scan): report=self.check(expect=['uncommitted','inspection-failed'])
        self.assertEqual(self.paths(report,'uncommitted'),['.agents/skills/bmad-b/loose.md'])   # the sibling is still seen
        self.assertEqual(self.changed(report),[])                                               # and nothing is called missing
        self.assertIn(self.S+'/resources: cannot be listed',report['inspection_errors'])
    def test_a_nested_repositorys_own_files_are_listed_as_uncommitted(self):
        P=self.healthy();self.git('init','-q',cwd=P/self.S)
        report=self.reasons('nested-repository','uncommitted')
        self.assertIn(self.S+'/.git/HEAD',self.paths(report,'uncommitted'))
        self.assertEqual(report['nested_repositories'],[self.S+'/.git'])
    def test_a_head_whose_commit_cannot_be_read_is_a_git_failure(self):
        P=self.healthy();oid=self.git('rev-parse','HEAD').stdout.strip()
        os.remove(P/'.git/objects'/oid[:2]/oid[2:])
        report=self.check(expect=['git-failed']);self.assertIn('git failed',self.output)
    def test_python_and_git_agree_on_the_raw_object_id(self):
        P=self.healthy();f=P/self.S/'SKILL.md'
        self.assertEqual(m._blob_id(f.read_bytes(),40),self.git('hash-object','--no-filters','--',str(f)).stdout.strip())
    def test_committed_link_fixed_only_on_disk(self):
        P=self.project;self.real('.agents/skills','bmad-a');self.link('.claude/skills','bmad-a',str(P/self.S))
        (P/'_bmad').mkdir();(P/'_bmad/c').write_text('c');self.git('init','-q');self.commit()
        os.remove(P/'.claude/skills/bmad-a');self.pair('bmad-a')
        self.assertEqual(self.changed(self.check(expect=['changed'])),['.claude/skills/bmad-a'])
    def test_committed_installer_link_removed_only_on_disk(self):
        P=self.healthy(repo=False);self.link('.claude/skills','agentic-flow',str(m.ROOT/'skills/agentic-flow'))
        self.git('init','-q');self.commit();os.remove(P/'.claude/skills/agentic-flow')
        self.assertEqual(self.changed(self.check(expect=['changed'])),['.claude/skills/agentic-flow'])
    def test_committed_link_replaced_by_a_regular_file(self):
        P=self.healthy();os.symlink('resources/r1.md',P/self.S/'ln');self.commit()
        os.remove(P/self.S/'ln');(P/self.S/'ln').write_text('resources/r1.md')
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/ln'])
    def test_edited_file_also_when_git_is_told_to_assume_it_unchanged(self):
        P=self.healthy();f=P/self.S/'SKILL.md';f.write_text('edited\n')
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/SKILL.md'])
        self.git('update-index','--assume-unchanged',self.S+'/SKILL.md')
        self.assertEqual(self.git('status','--porcelain').stdout,'')
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/SKILL.md'])
    def test_resource_deleted_under_skip_worktree(self):
        P=self.healthy();self.git('update-index','--skip-worktree',self.S+'/resources/r1.md');os.remove(P/self.S/'resources/r1.md')
        self.assertEqual(self.git('status','--porcelain').stdout,'')
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/resources/r1.md'])
    def test_lost_executable_bit_with_file_mode_tracking_off(self):
        P=self.healthy();self.git('config','core.fileMode','false');(P/self.S/'scripts/run.sh').chmod(0o644)
        self.assertEqual(self.git('status','--porcelain').stdout,'')
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/scripts/run.sh'])
    def test_line_endings_are_compared_as_raw_bytes(self):
        P=self.healthy(repo=False);(P/self.S/'crlf.md').write_bytes(b'x\r\ny\r\n')
        self.git('init','-q');self.commit();self.git('config','core.autocrlf','true')
        self.check(expect=[])                                    # committed with CRLF, unchanged
        (P/self.S/'SKILL.md').write_bytes((P/self.S/'SKILL.md').read_bytes().replace(b'\n',b'\r\n'))
        self.assertEqual(self.git('hash-object','--',self.S+'/SKILL.md').stdout.strip(),      # git's filtered id still matches
                         self.git('rev-parse','HEAD:'+self.S+'/SKILL.md').stdout.strip())
        self.assertEqual(self.changed(self.check(expect=['changed'])),[self.S+'/SKILL.md'])
    def test_a_configured_clean_filter_is_never_run(self):
        P=self.healthy();sentinel=self.base/'FILTER-RAN'
        (P/'.gitattributes').write_text('*.md filter=boom\n')
        self.git('config','filter.boom.clean',f"sh -c 'touch {shlex.quote(str(sentinel))}; cat'")
        self.git('hash-object','--',self.S+'/SKILL.md');self.assertTrue(sentinel.exists());sentinel.unlink()   # the control
        self.check(expect=[]);self.assertFalse(sentinel.exists())
    def test_staged_but_uncommitted_skill(self):
        P=self.healthy();self.real('.agents/skills','bmad-new');self.pair('bmad-new');self.git('add','-A')
        report=self.check(expect=['uncommitted'])
        self.assertIn('.claude/skills/bmad-new',self.paths(report,'uncommitted'))
        self.assertIn('.agents/skills/bmad-new/SKILL.md',self.paths(report,'uncommitted'))
    def test_ignored_files_are_listed_one_by_one_staged_or_not(self):
        P=self.project;(P/'.gitignore').write_text('resources/\n')
        self.healthy(names=('bmad-a',));(P/self.S/'resources/r2.md').write_text('2');(P/self.S/'resources/deep').mkdir()
        (P/self.S/'resources/deep/r3.md').write_text('3')
        want=[self.S+'/resources/'+n for n in ('deep/r3.md','r1.md','r2.md')]
        self.assertEqual(self.paths(self.check(expect=['ignored']),'ignored'),want)
        self.git('add','-f',self.S+'/resources/r2.md')
        self.assertEqual(self.paths(self.check(expect=['ignored']),'ignored'),want)
    def test_rule_matching_only_a_paired_link(self):
        P=self.project;(P/'.gitignore').write_text('.claude/skills/bmad-a\n');self.healthy(names=('bmad-a',))
        self.assertEqual(self.paths(self.check(expect=['ignored']),'ignored'),['.claude/skills/bmad-a'])
    def test_untracked_file_no_rule_matches_and_a_name_with_a_space(self):
        P=self.healthy();(P/self.S/'new file.md').write_text('x')
        self.assertEqual(self.paths(self.check(expect=['uncommitted']),'uncommitted'),[self.S+'/new file.md'])
        self.commit();self.check(expect=[])
    def test_skill_folder_that_is_a_submodule(self):
        inner=self.base/'inner';self.real('.','bmad-a',inner);self.git('init','-q',cwd=inner);self.commit(inner)
        P=self.project;(P/'.agents').mkdir();self.git('clone','-q',str(inner),str(P/'.agents/skills'))
        self.pair('bmad-a');(P/'_bmad').mkdir();(P/'_bmad/c').write_text('c');self.git('init','-q');self.commit()
        self.assertIn('160000',self.git('ls-tree','HEAD','.agents/').stdout)
        report=self.reasons('nested-repository')
        self.assertNotIn('git-failed',report['reasons']);self.assertIn('.agents/skills',report['nested_repositories'])
    def test_parent_folder_committed_as_a_submodule_with_nothing_checked_out(self):
        inner=self.base/'inner';self.real('.','bmad-a',inner);self.git('init','-q',cwd=inner);self.commit(inner)
        oid=self.git('rev-parse','HEAD',cwd=inner).stdout.strip()
        for parent in ('.agents','.claude'):
            P=self.base/('gl-'+parent);P.mkdir();(P/'_bmad').mkdir();(P/'_bmad/c').write_text('c')
            self.git('init','-q',cwd=P);self.commit(P)
            self.git('update-index','--add','--cacheinfo',f'160000,{oid},{parent}',cwd=P);self.git('commit','-q','-m','link',cwd=P)
            report=self.check(P);self.assertIn('nested-repository',report['reasons']);self.assertEqual(report['nested_repositories'],[parent])
    def test_bmad_holding_only_a_submodule_is_not_committed(self):
        inner=self.base/'inner';(inner).mkdir();(inner/'f').write_text('x');self.git('init','-q',cwd=inner);self.commit(inner)
        P=self.healthy(repo=False);shutil.rmtree(P/'_bmad');self.git('init','-q');self.commit()
        oid=self.git('rev-parse','HEAD',cwd=inner).stdout.strip()
        self.git('update-index','--add','--cacheinfo',f'160000,{oid},_bmad');self.git('commit','-q','-m','link')
        self.check(expect=['bmad-not-committed'])
    def test_subfolder_project_beside_a_sibling_and_under_a_root_with_the_same_paths(self):
        repo=self.base/'repo';one=repo/'one';two=repo/'two';one.mkdir(parents=True);two.mkdir()
        self.healthy(one,repo=False);self.healthy(two,repo=False)
        self.real('.agents/skills','bmad-a',repo,text='the root has other content\n')
        self.git('init','-q',cwd=repo);self.commit(repo)
        shutil.rmtree(one/'_bmad');self.commit(repo);(one/'_bmad').mkdir()
        (two/self.S/'loose.md').write_text('x');(two/'_bmad/config.toml').write_text('edited\n')
        self.assertEqual(self.check(one,admin=[repo/'.git'])['reasons'],['bmad-not-committed'])
        report=self.check(two,admin=[repo/'.git'])
        self.assertEqual(report['reasons'],['uncommitted']);self.assertEqual(report['git']['uncommitted'],[self.S+'/loose.md'])
    def test_linked_worktree_is_judged_by_its_own_commit(self):
        P=self.project;(P/'README').write_text('x');self.git('init','-q');self.commit()
        self.git('branch','bare');self.healthy(repo=False);self.commit()
        tree=self.base/'tree';self.git('worktree','add','-q',str(tree),'bare')
        self.check(expect=[])
        report=self.check(tree,admin=[P/'.git'])
        self.assertEqual(report['reasons'],['no-bmad-skill','bmad-not-committed'])
    def test_unreadable_file_and_unlistable_folder(self):
        P=self.healthy();real_read=Path.read_bytes;real_scan=os.scandir
        def read(path):
            if path.name=='r1.md': raise PermissionError(13,'Permission denied')
            return real_read(path)
        with mock.patch.object(Path,'read_bytes',read): self.check(expect=['inspection-failed'])
        self.assertIn('could not be read',self.output)
        def scan(path):
            if str(path).endswith('resources'): raise PermissionError(13,'Permission denied')
            return real_scan(path)
        with mock.patch.object(m.os,'scandir',scan): self.reasons('inspection-failed')
    def test_git_missing_or_failing(self):
        P=self.healthy()
        with mock.patch.dict(os.environ,{'PATH':str(self.base/'nowhere')}): self.check(expect=['git-failed'])
        (P/'.git/HEAD').write_text('garbage\n')
        report=self.check();self.assertTrue({'git-failed','not-a-repository'}&set(report['reasons']),report['reasons'])

class SkillsReasons(SkillsCase):
    def test_no_bmad_skill_and_only_a_non_bmad_skill(self):
        self.git('init','-q');(self.project/'_bmad').mkdir();(self.project/'_bmad/c').write_text('c');self.commit()
        self.check(expect=['no-bmad-skill'])
        self.real('.agents/skills','mine');self.pair('mine');self.commit();self.check(expect=['no-bmad-skill'])
    def test_project_as_base_init_leaves_it(self):
        for folder in m.SKILL_FOLDERS:
            for skill in (m.ROOT/'skills').iterdir(): self.link(folder,skill.name,str(skill))
        self.reasons('installer-link','no-bmad-skill')
    def test_real_skills_in_claude_only_committed(self):
        self.real('.claude/skills','bmad-a');(self.project/'_bmad').mkdir();(self.project/'_bmad/c').write_text('c')
        self.git('init','-q');self.commit()
        report=self.check(expect=['unpaired'])
        self.assertEqual(report['unpaired'],[{'name':'bmad-a','real_in':'.claude/skills','missing_in':'.agents/skills','occupied':False}])
    def test_unpaired_with_a_plain_file_in_the_way(self):
        self.healthy(repo=False);os.remove(self.project/'.claude/skills/bmad-b');(self.project/'.claude/skills/bmad-b').write_text('x')
        report=self.reasons('unpaired');self.assertTrue(report['unpaired'][0]['occupied']);self.assertIn('in the way',self.output)
    def test_real_opposite_an_installer_link(self):
        self.healthy(repo=False);os.remove(self.project/'.claude/skills/bmad-a');self.link('.claude/skills','bmad-a',str(m.ROOT/'skills/bmad-a'))
        report=self.reasons('installer-link');self.assertNotIn('unpaired',report['reasons'])
    def test_in_project_absolute_link_and_obstruction(self):
        self.healthy(repo=False);self.real('.claude/skills','mine');self.link('.agents/skills','mine',str(self.project/'.claude/skills/mine'))
        self.link('.claude/skills','odd',str(self.base/'elsewhere'))
        self.reasons('in-project-absolute-link','obstruction')
    def test_nested_repository_inside_a_skill(self):
        self.healthy(repo=False);self.git('init','-q',cwd=self.project/'.agents/skills/bmad-a')
        report=self.reasons('nested-repository');self.assertEqual(report['nested_repositories'],['.agents/skills/bmad-a/.git'])
    def test_marker(self):
        self.healthy();(self.project/m.OWN_MARKER).write_text('[]');self.reasons('marker')
    def test_not_a_repository_and_no_commit(self):
        self.healthy(repo=False);self.check(expect=['not-a-repository'])
        self.git('init','-q');self.check(expect=['no-commit'])
    def test_bmad_absent_and_present_but_not_committed(self):
        P=self.healthy();shutil.rmtree(P/'_bmad');self.commit();self.check(expect=['bmad-not-committed'])
        (P/'_bmad').mkdir();(P/'_bmad/c').write_text('c');self.check(expect=['bmad-not-committed'])
    def test_committed_real_skill_named_agentic_flow_is_the_projects_own(self):
        self.healthy(names=('bmad-a','agentic-flow'));self.check(expect=[])

class SkillsInit(SkillsCase):
    def entries(self,project=None):
        project=project or self.project;out={}
        for folder in m.SKILL_FOLDERS:
            here=project/folder
            out[folder]={p.name:(os.readlink(p) if p.is_symlink() else 'DIR') for p in sorted(here.iterdir())} if here.is_dir() and not here.is_symlink() else None
        return out
    def init(self,project=None):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): w=m.Writer();m.init(project or self.project,w)
        return out.getvalue(),w
    def twice(self,project=None):
        project=project or self.project;before={f:_snapshot(project/f) for f in m.SKILL_FOLDERS}
        self.init(project);after={f:_snapshot(project/f) for f in m.SKILL_FOLDERS}
        _,second=self.init(project);self.assertEqual(second.changes,[])
        self.assertEqual({f:_snapshot(project/f) for f in m.SKILL_FOLDERS},after)   # the second run changed nothing on disk either
        for folder in m.SKILL_FOLDERS:   # everything that was there is as it was
            self.assertEqual({k:v for k,v in after[folder].items() if k in before[folder]},before[folder])
        return {f:sorted(set(after[f])-set(before[f])) for f in m.SKILL_FOLDERS}
    def test_owning_project_with_real_skills_in_claude_only(self):
        self.real('.claude/skills','bmad-a');self.real('.claude/skills','bmad-mine');self.real('.claude/skills','deploy')
        self.assertEqual(self.twice(),{'.claude/skills':[],'.agents/skills':['bmad-a','bmad-mine','deploy']})
        self.assertEqual(self.entries()['.agents/skills'],{n:f'../../.claude/skills/{n}' for n in ('bmad-a','bmad-mine','deploy')})
        self.assertEqual(m.classify_skills(self.project)['.agents/skills']['entries']['paired'],['bmad-a','bmad-mine','deploy'])
    def test_owning_project_in_the_bmad_7_layout_and_with_agents_only(self):
        self.healthy(repo=False);self.assertEqual(self.twice(),{'.claude/skills':[],'.agents/skills':[]})
        other=self.base/'agents-only';other.mkdir();self.real('.agents/skills','bmad-a',other)
        self.assertEqual(self.twice(other),{'.claude/skills':[],'.agents/skills':[]})
        self.assertFalse((other/'.claude/skills').exists())
    def test_marker_alone_makes_the_project_owning(self):
        (self.project/'.agents/skills').mkdir(parents=True);(self.project/m.OWN_MARKER).write_text('[]')
        self.assertEqual(self.twice(),{'.claude/skills':[],'.agents/skills':[]})
    def test_owning_project_keeps_old_links_obstructions_and_occupied_names(self):
        c='.claude/skills';a='.agents/skills'
        self.real(c,'bmad-a');self.real(c,'held');(self.project/a).mkdir(parents=True);(self.project/a/'held').write_text('mine')
        self.link(c,'bmad-old',str(m.ROOT/'skills/bmad-b'));self.link(c,'foreign',str(self.base/'elsewhere'));(self.project/a/'nodoc').mkdir()
        self.assertEqual(self.twice(),{c:[],a:['bmad-a']})
        self.assertEqual((self.project/a/'held').read_text(),'mine')
    def test_owning_project_keeps_a_direct_link_to_a_moved_checkout(self):
        old=self.base/'old-checkout'
        link=m.HOME/'.local/share/executable-workflow';link.parent.mkdir(parents=True);link.symlink_to(old,target_is_directory=True)
        self.real('.claude/skills','bmad-a');stale=self.link('.claude/skills','bmad-b',str(old/'skills/bmad-b'))
        m.globals_setup(m.Writer());self.twice()
        self.assertEqual(os.readlink(stale),str(old/'skills/bmad-b'))
        report=self.reasons('installer-link')                       # the full report, with its no-write proof and exit 1
        self.assertEqual(report['folders']['.claude/skills']['entries']['installer-link'],['bmad-b'])
        self.assertIn('installer-link: bmad-b',self.output);self.assertEqual(os.readlink(stale),str(old/'skills/bmad-b'))
    def test_unreadable_skill_folder_gets_no_skills_because_ownership_is_unknown(self):
        self.real('.agents/skills','bmad-own');self.link('.claude/skills','bmad-b',str(self.base/'old/skills/bmad-b'))
        real_scan=os.scandir
        def scan(path):
            if str(path).endswith('.agents/skills'): raise PermissionError(13,'Permission denied')
            return real_scan(path)
        before={f:_snapshot(self.project/f) for f in m.SKILL_FOLDERS};out=io.StringIO()
        with mock.patch.object(m.os,'scandir',scan),contextlib.redirect_stdout(out): m.init(self.project,m.Writer())
        self.assertEqual(before,{f:_snapshot(self.project/f) for f in m.SKILL_FOLDERS})
        self.assertIn('could not be read, so no skills were linked',out.getvalue())
        self.assertEqual(self.twice(),{'.claude/skills':[],'.agents/skills':[]})   # readable again: it owns, so still nothing of the workflow's
    def test_linked_or_blocked_skill_folder_gets_no_skills(self):
        for rel in m.SKILL_PARENTS:
            for state in ('link','dangling','file'):
                for owning in (True,False):
                    project=self.base/f'k8a-{rel.replace("/","-")}-{state}-{owning}';project.mkdir()
                    sentinel=self.base/('sentinel-'+project.name)
                    free='.agents/skills' if rel.startswith('.claude') else '.claude/skills'
                    if owning: self.real(free,'bmad-own',project)
                    path=project/rel;path.parent.mkdir(parents=True,exist_ok=True)
                    if state=='file': path.write_text('x')
                    else:
                        if state=='link': (sentinel/'skills').mkdir(parents=True);(sentinel/'keep').write_text('k')
                        path.symlink_to(sentinel,target_is_directory=True)
                    before=({f:_snapshot(project/f) for f in m.SKILL_FOLDERS},_snapshot(sentinel))
                    out=io.StringIO();raised=None
                    with contextlib.redirect_stdout(out):
                        try: m.init(project,m.Writer())
                        except Exception as error: raised=error
                    case=(rel,state,owning)
                    self.assertEqual(out.getvalue().splitlines()[0],f'{rel} is a symlink or not a folder: no skills were linked in {project}',case)
                    self.assertEqual(raised is not None,rel=='.claude' and state!='link',(case,raised))   # the settings write, as before
                    after=({f:_snapshot(project/f) for f in m.SKILL_FOLDERS},_snapshot(sentinel))
                    if rel=='.claude' and state=='link':   # settings still go through a linked .claude (D12)
                        self.assertEqual(set(after[1])-set(before[1]),{'settings.json'},case);after[1].pop('settings.json')
                    self.assertEqual(before,after,case)
    def expected(self,mapping,**places):
        return {f:{n:(t.format(**places) if t!='DIR' else t) for n,t in names.items()} for f,names in mapping.items()}
    WF=('agentic-flow','bmad-a','bmad-b','executable-workflow')
    def test_non_owning_project_gets_what_the_base_revision_gives(self):
        places={'root':str(m.ROOT),'install':str(m.HOME/'.local/share/agentic-flow'),'project':str(self.project.resolve())}
        direct={f:{n:'{root}/skills/'+n for n in self.WF} for f in m.SKILL_FOLDERS}
        self.init();self.assertEqual(self.entries(),self.expected(direct,**places))
        mine=self.base/'with-mine';mine.mkdir();self.real('.claude/skills','mine',mine);self.init(mine)
        want={f:dict(v) for f,v in direct.items()};want['.claude/skills']['mine']='DIR';want['.agents/skills']['mine']='{project}/.claude/skills/mine'
        self.assertEqual(self.entries(mine),self.expected(want,root=str(m.ROOT),project=str(mine.resolve())))
        clash=self.base/'clash';clash.mkdir();self.real('.claude/skills','agentic-flow',clash);self.init(clash)
        want={f:dict(v) for f,v in direct.items()};want['.claude/skills']['agentic-flow']='DIR'
        self.assertEqual(self.entries(clash),self.expected(want,**places))
        m.globals_setup(m.Writer());stable=self.base/'after-setup';stable.mkdir();self.init(stable)
        self.assertEqual(self.entries(stable),self.expected({f:{n:'{install}/skills/'+n for n in self.WF} for f in m.SKILL_FOLDERS},**places))
        _,again=self.init(stable);self.assertEqual(again.changes,[])

class SkillsThroughAfp(SkillsCase):
    AFP=SOURCE.parent/'setup/afp.py'
    def afp(self,*args,python=(),packages=True):
        return subprocess.run([sys.executable,*python,str(self.AFP),'workflow',*args],capture_output=True,text=True,env=self.child_env(packages))
    def copy_skills(self):
        # The real workflow runs here, so the project's skills are real copies made by hand.
        for name in ('bmad-a',): self.real('.agents/skills',name);self.pair(name)
        (self.project/'_bmad').mkdir();(self.project/'_bmad/c').write_text('c');self.git('init','-q');self.commit()
    def test_exit_codes_pass_through_in_both_argument_forms(self):
        self.copy_skills()
        for form in (('skills','check'),('--','skills','check')):
            ok=self.afp(*form,str(self.project));self.assertEqual(ok.returncode,0,ok.stdout+ok.stderr)
            self.assertIn('committed and complete',ok.stdout);self.assertNotIn('"changes"',ok.stdout)
        (self.project/'.agents/skills/bmad-a/new.md').write_text('x')
        for form in (('skills','check'),('--','skills','check')):
            found=self.afp(*form,str(self.project));self.assertEqual(found.returncode,1,found.stdout+found.stderr)
            self.assertIn('not ready (uncommitted)',found.stdout)
            refused=self.afp(*form,str(self.base/'missing'));self.assertEqual(refused.returncode,3,refused.stdout+refused.stderr)
            self.assertIn('skills check refused',refused.stdout)
            for run in (found,refused): self.assertNotIn('"changes"',run.stdout+run.stderr)
        self.assertIn('skills check PROJECT',self.afp().stdout)
    def test_both_commands_write_nothing_for_exit_0_1_and_3(self):
        # In their own processes: the project, its .git and the workflow's backups folder are the same afterwards.
        self.copy_skills();os.utime(self.project/'.agents/skills/bmad-a/SKILL.md')
        blocked=self.base/'blocked';(blocked/'.claude').mkdir(parents=True);(blocked/'.claude/skills').write_text('x')
        for launch in ((str(SOURCE/'manage.py'),),(str(self.AFP),'workflow'),(str(self.AFP),'workflow','--')):
            run=self.command(*launch,'skills','check',str(self.project));self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            run=self.command(*launch,'skills','check',str(blocked),project=blocked);self.assertEqual(run.returncode,3,run.stdout+run.stderr)
        (self.project/'.agents/skills/bmad-a/new.md').write_text('x')
        for launch in ((str(SOURCE/'manage.py'),),(str(self.AFP),'workflow'),(str(self.AFP),'workflow','--')):
            run=self.command(*launch,'skills','check',str(self.project));self.assertEqual(run.returncode,1,run.stdout+run.stderr)
    def test_checking_a_checkout_of_this_repository_leaves_no_bytecode_in_it(self):
        # afp imports its own modules before it runs anything; a copy with no caches shows whether it writes any.
        checkout=self.base/'checkout';skip=shutil.ignore_patterns('__pycache__','*.pyc')
        for part in ('setup','scripts'): shutil.copytree(SOURCE.parent/part,checkout/part,ignore=skip)
        shutil.copytree(SOURCE,checkout/'workflow',ignore=shutil.ignore_patterns('__pycache__','*.pyc','node_modules','backups','skills','tests'))
        run=self.command(str(checkout/'setup/afp.py'),'workflow','skills','check',str(checkout),project=checkout)
        self.assertEqual(run.returncode,1,run.stdout+run.stderr);self.assertIn('no-bmad-skill',run.stdout)
        self.assertEqual([str(p) for p in checkout.rglob('__pycache__')],[])
    def test_missing_packages_message(self):
        r=self.afp('skills','check',str(self.project),python=('-S',),packages=False)
        self.assertEqual(r.returncode,1);self.assertIn('Python packages missing',r.stdout);self.assertNotIn('Traceback',r.stdout+r.stderr)
    def test_earlier_checkout_has_no_skills_command(self):
        earlier=self.base/'earlier';earlier.mkdir();ran=self.base/'STUB-RAN'
        (earlier/'manage.py').write_text(f'open({str(ran)!r},"w").close()\n')
        share=m.HOME/'.local/share/executable-workflow';share.parent.mkdir(parents=True);share.symlink_to(earlier,target_is_directory=True)
        for form in (('skills','check'),('--','skills','check')):
            for options in ({},{'python':('-S',),'packages':False}):
                r=self.afp(*form,str(self.project),**options)
                self.assertEqual(r.returncode,1,r.stdout+r.stderr);self.assertIn('has no skills command',r.stdout)
                self.assertIn('afp workflow switch',r.stdout);self.assertNotIn('Python packages missing',r.stdout)
        self.assertFalse(ran.exists())

class SkillsDocuments(unittest.TestCase):
    def test_readmes_describe_the_check_and_what_init_leaves_alone(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            self.assertIn('skills check',text)
            for code in ('exit 0','exit 1','exit 3'): self.assertIn(code,text)
            self.assertIn('no longer repoints',text);self.assertIn('skills own',text)
            self.assertIn('links no skills where a skill folder',text);self.assertIn('dangles until it is removed',text)
        self.assertIn('the one thing set-up may add there is a relative link in `.agents/skills`',flat(SOURCE.parent/'README.md'))
        self.assertIn('adds no workflow skill to a project that has its own BMAD skills',flat(SOURCE/'README.md'))
        self.assertIn('\n145. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())


# ---- Story 0d2a: `skills own` pairs a project's own skills and removes the workflow's links ----
class SkillsOwn(SkillsCase):
    C='.claude/skills';A='.agents/skills'
    def exos(self,project=None,agents=True):
        # Like ExecutableOS: real skills under .claude/skills; the other folder linked to the workflow or by absolute path.
        P=project or self.project
        for name in ('bmad-a','bmad-b','deploy'): self.real(self.C,name,P)
        for name in ('agentic-flow','executable-workflow'): self.link(self.C,name,str(m.ROOT/'skills'/name),P)
        if agents:
            for name in ('bmad-a','bmad-b','agentic-flow','executable-workflow'): self.link(self.A,name,str(m.ROOT/'skills'/name),P)
            self.link(self.A,'deploy',str(P/self.C/'deploy'),P)            # what init makes for a project's own skill
        (P/'_bmad').mkdir(exist_ok=True);(P/'_bmad/config.toml').write_text('[core]\n')
        return P
    def difference(self,before,after):
        # Every path whose kind, mode, link text or bytes differ, with both states.
        return {rel:(before.get(rel),after.get(rel)) for rel in sorted(set(before)|set(after)) if before.get(rel)!=after.get(rel)}
    def recorded(self,changes,project):
        # A manifest as the difference it claims: path -> (link text before, link text after).
        out={}
        for c in changes:
            self.assertEqual(set(c)-{'path','existed','symlink','link','removed'},set(),c)
            self.assertNotIn(c['path'],out);self.assertEqual(c['existed'],'symlink' in c);self.assertEqual(c.get('removed',False),'link' not in c)
            out[os.path.relpath(c['path'],project)]=(c.get('symlink'),c.get('link'))
        return out
    def std(self,project=None,agents=True,**other):
        # What a run changes in the exos fixture: path -> (link text before, after). other: paths to set, or None to drop.
        P=project or self.project
        out={f'{self.C}/{n}':(str(m.ROOT/'skills'/n),None) for n in ('agentic-flow','executable-workflow')}
        if agents:
            out.update({f'{self.A}/{n}':(str(m.ROOT/'skills'/n),None) for n in ('agentic-flow','executable-workflow')})
            out.update({f'{self.A}/{n}':(str(m.ROOT/'skills'/n),self.PAIRED[n]) for n in ('bmad-a','bmad-b')})
            out[f'{self.A}/deploy']=(str(P/self.C/'deploy'),self.PAIRED['deploy'])
        else: out.update({f'{self.A}/{n}':(None,self.PAIRED[n]) for n in self.PAIRED})
        for rel,value in other.items():
            if value is None: del out[rel]
            else: out[rel]=value
        return out
    def own(self,*flags,project=None,expect=None,given=None,writes=None,changes=None,record=True,folders=0o755):
        # Runs the command with the whole project, the sentinel outside it and the record folder compared before and
        # after. A run that must not write must leave the project exactly as it was, folders included. A run that
        # writes must be given `changes`, the whole difference the test expects (path -> link text before, after):
        # only top-level links of the two skill folders may differ, and the two folders may be created.
        P=Path(project or self.project);sentinel=self.base/'elsewhere';sentinel.mkdir(exist_ok=True);(sentinel/'keep').write_text('k')
        before=_snapshot(P);outside=_snapshot(sentinel);records=len(self.manifests());store=_snapshot(m.ROOT/'backups')
        out=io.StringIO()
        with contextlib.redirect_stdout(out): code=m.skills_own(given or P,dry_run='--dry-run' in flags,drop='--drop-workflow-links' in flags)
        self.output=out.getvalue();after=_snapshot(P)
        self.changed={}
        for rel,(was,now) in self.difference(before,after).items():
            parts=Path(rel).parts
            if was is None and now==('dir',folders) and rel in ('.agents','.agents/skills','.claude','.claude/skills'): continue
            self.assertTrue(len(parts)==3 and '/'.join(parts[:2]) in m.SKILL_FOLDERS,(rel,was,now,self.output))
            for state in (was,now): self.assertTrue(state is None or state[0]=='link',(rel,was,now,self.output))
            self.changed[rel]=(was and was[1],now and now[1])
        self.assertEqual(outside,_snapshot(sentinel))
        new=self.manifests()[records:]
        if writes is None: writes='--dry-run' not in flags
        if not writes: self.assertEqual((self.difference(before,after),new),({},[]),self.output)   # not even a folder
        else: self.assertEqual(self.changed,changes,self.output)                                # all of it, exactly
        # The record is exactly what changed on disk: nothing unrecorded, nothing recorded that did not happen.
        if record: self.assertEqual(self.recorded([c for manifest in new for c in manifest],P),self.changed,self.output)
        self.assertLessEqual(len(new),1)
        added=self.difference(store,_snapshot(m.ROOT/'backups'))     # in the record folder: this run's folder and manifest, or nothing
        self.assertEqual(len(added),2 if new else 0,added)
        if expect is not None: self.assertEqual(code,expect,self.output)
        return code
    def links(self,project=None):
        P=project or self.project
        return {f:{p.name:os.readlink(p) for p in sorted((P/f).iterdir()) if p.is_symlink()} if (P/f).is_dir() else {} for f in m.SKILL_FOLDERS}
    def manifests(self):
        if (m.ROOT/'backups').is_symlink() or not (m.ROOT/'backups').is_dir(): return []
        return [json.loads(p.read_text()) for p in sorted((m.ROOT/'backups').glob('*/manifest.json'))]
    PAIRED={n:f'../../.claude/skills/{n}' for n in ('bmad-a','bmad-b','deploy')}

    def test_executableos_like_project_is_paired_and_the_workflows_links_removed(self):
        P=self.exos();was={n:os.readlink(P/self.A/n) for n in ('bmad-a','bmad-b','deploy')}
        expected={f'{f}/{n}':(str(m.ROOT/'skills'/n),None) for f in m.SKILL_FOLDERS for n in ('agentic-flow','executable-workflow')}
        expected.update({f'{self.A}/{n}':(was[n],self.PAIRED[n]) for n in was})
        self.assertEqual(expected,self.std())
        self.own(expect=0,changes=expected)
        self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
        self.assertEqual(self.recorded(self.manifests()[0],P),expected)
        self.assertIn('Next: git -C',self.output);self.assertIn(f'add {self.C} {self.A} _bmad',self.output)
        self.assertIn('paired: bmad-a, bmad-b, deploy',self.output)
        self.own(expect=0,writes=False);self.assertIn('nothing to change',self.output);self.assertEqual(len(self.manifests()),1)   # the second run
        kinds=m.classify_skills(P)
        for folder in m.SKILL_FOLDERS:
            self.assertEqual(kinds[folder]['entries']['installer-link']+kinds[folder]['entries']['in-project-absolute-link'],[])
    def test_other_folder_missing_altogether(self):
        P=self.exos(agents=False);self.assertFalse((P/'.agents').exists())
        self.own('--dry-run',expect=0);self.assertFalse(os.path.lexists(P/'.agents'))
        self.own(expect=0,changes=self.std(agents=False));self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
        self.assertIn('create (3)',self.output)
    def test_a_folder_made_for_a_project_with_its_own_skills_follows_the_umask(self):
        P=self.exos(agents=False);old=os.umask(0o077)
        try: self.own(expect=0,changes=self.std(agents=False),folders=0o700)      # as before the copy existed; all else as ever
        finally: os.umask(old)
        self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
    def test_everything_in_the_way_is_named_at_once(self):
        P=self.exos();self.git('init','-q');self.git('config','core.symlinks','false');(m.ROOT/'backups').write_text('x')
        self.own(expect=3,writes=False)
        for say in ('nothing was changed. 2 things to see to','core.symlinks','could not be recorded'): self.assertIn(say,self.output)
    def test_real_skills_in_agents_get_their_pair_in_claude(self):
        P=self.project;self.real(self.A,'bmad-a');self.real(self.A,'tool');self.link(self.C,'bmad-a',str(m.ROOT/'skills/bmad-a'))
        self.own(expect=0,changes={f'{self.C}/bmad-a':(str(m.ROOT/'skills/bmad-a'),'../../.agents/skills/bmad-a'),f'{self.C}/tool':(None,'../../.agents/skills/tool')})
        self.assertEqual(self.links()[self.C],{'bmad-a':'../../.agents/skills/bmad-a','tool':'../../.agents/skills/tool'})
        self.assertIn(f'add {self.C} {self.A}, commit',self.output)                              # no _bmad here, so it is not named
    def test_bmad_7_layout_needs_nothing_and_leaves_no_backup(self):
        self.healthy(repo=False);before=self.links()
        self.own(expect=0,writes=False);self.assertEqual(self.links(),before);self.assertEqual(self.manifests(),[])
        self.assertFalse(os.path.lexists(m.ROOT/'backups'));self.assertIn('nothing to change',self.output)
    def test_workflow_bmad_links_hold_everything_until_the_flag(self):
        P=self.exos();self.real(self.C,'bmad-mine');shutil.rmtree(P/self.C/'bmad-b');os.remove(P/self.A/'bmad-b')
        for folder in m.SKILL_FOLDERS: self.link(folder,'bmad-b',str(m.ROOT/'skills/bmad-b'))     # the workflow's, not the project's
        before=self.links()
        self.own(expect=1,writes=False);self.assertEqual(self.links(),before);self.assertEqual(self.manifests(),[])
        self.assertIn('held (2)',self.output);self.assertIn('--drop-workflow-links',self.output);self.assertNotIn('Next:',self.output)
        for word in ('replace (','remove (','create ('): self.assertNotIn(word,self.output)      # the plan shows only what is held
        self.own('--dry-run',expect=1);self.assertEqual(self.links(),before)
        gone=(str(m.ROOT/'skills/bmad-b'),None)
        self.own('--drop-workflow-links',expect=0,changes=self.std(**{f'{self.A}/bmad-b':gone,f'{self.C}/bmad-b':gone,f'{self.A}/bmad-mine':(None,'../../.claude/skills/bmad-mine')}))
        self.assertEqual(self.links(),{self.C:{},self.A:{n:f'../../.claude/skills/{n}' for n in ('bmad-a','bmad-mine','deploy')}})
    def test_other_installer_links_are_removed_whatever_their_name(self):
        P=self.exos();self.link(self.C,'old-tool',str(m.ROOT/'skills/gone'));self.link(self.A,'old-tool',str(m.ROOT/'skills/gone'))
        gone=(str(m.ROOT/'skills/gone'),None)
        self.own(expect=0,changes=self.std(**{f'{self.C}/old-tool':gone,f'{self.A}/old-tool':gone}));self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
    def test_blocked_names_obstructions_and_foreign_links_are_reported_and_kept(self):
        P=self.exos();(self.base/'elsewhere').mkdir();(self.base/'elsewhere/keep').write_text('k')
        os.remove(P/self.A/'bmad-a');(P/self.A/'bmad-a').write_text('mine')                 # occupied
        self.real(self.C,'bmad-x.pyc');(P/self.A/'bmad-x.pyc').write_text('cache')          # a cache-named file: not occupied, yet there
        os.remove(P/self.A/'bmad-b');self.link(self.A,'bmad-b',str(self.base/'elsewhere'))  # an obstruction opposite a real skill
        self.link(self.C,'foreign',str(self.base/'elsewhere'))
        self.own('--dry-run',expect=1);self.own(expect=1,changes=self.std(**{f'{self.A}/bmad-a':None,f'{self.A}/bmad-b':None}))
        self.assertEqual(self.links(),{self.C:{'foreign':str(self.base/'elsewhere')},self.A:{'bmad-b':str(self.base/'elsewhere'),'deploy':'../../.claude/skills/deploy'}})
        self.assertEqual((P/self.A/'bmad-a').read_text(),'mine');self.assertEqual((P/self.A/'bmad-x.pyc').read_text(),'cache')
        self.assertIn('blocked (2):',self.output);self.assertIn('\n    .agents/skills/bmad-a (something of that name is in the way)\n',self.output)
        self.own(expect=1,writes=False);self.assertEqual(len(self.manifests()),1)            # again: same exit, nothing more written
    def test_an_absolute_link_to_elsewhere_in_the_project_is_an_obstruction_and_stays(self):
        P=self.exos();(P/'tools/x').mkdir(parents=True);(P/'tools/x/SKILL.md').write_text('x');self.link(self.C,'x',str(P/'tools/x'))
        self.own('--dry-run',expect=1)
        self.own(expect=1,changes=self.std());self.assertEqual(self.links()[self.C],{'x':str(P/'tools/x')});self.assertIn('Left for you: obstruction',self.output)
    def test_the_plan_names_every_entry_however_many(self):
        P=self.exos();names=[f'tool-{i:02d}' for i in range(12)]
        for name in names: self.real(self.C,name);self.link(self.A,name,str(P/self.C/name));self.link(self.A,f'old-{name}',str(m.ROOT/'skills/gone'))
        expected=self.std()
        for name in names: expected[f'{self.A}/{name}']=(str(P/self.C/name),f'../../.claude/skills/{name}');expected[f'{self.A}/old-{name}']=(str(m.ROOT/'skills/gone'),None)
        for flags in (('--dry-run',),()):
            self.own(*flags,expect=0,changes=expected)
            for name in names:
                self.assertIn(f'\n    {self.A}/{name} (was {P}/{self.C}/{name})\n',self.output)
                self.assertIn(f'\n    {self.A}/old-{name} (was {m.ROOT}/skills/gone)\n',self.output)
            self.assertNotIn('...',self.output.split('Skills in')[0])
        self.assertEqual(len(expected),3+12+12+4)
    def test_held_links_are_all_named(self):
        P=self.exos();names=[f'bmad-w{i:02d}' for i in range(12)]
        for name in names: self.link(self.A,name,str(m.ROOT/'skills'/name))
        self.own(expect=1,writes=False);self.assertIn('held (12):',self.output)
        for name in names: self.assertIn(f'\n    {self.A}/{name} (was {m.ROOT}/skills/{name})\n',self.output)
    def test_flags_must_be_written_out_in_full(self):
        P=self.exos();self.real(self.C,'bmad-mine');self.link(self.A,'bmad-w',str(m.ROOT/'skills/bmad-w'));before=_snapshot(P)
        for short in ('--drop','--dro','--drop-workflow-link','--dry','--d'):
            err=io.StringIO()
            with mock.patch.object(sys,'argv',['manage.py','skills','own',short,str(P)]),contextlib.redirect_stderr(err),self.assertRaises(SystemExit) as stop: m.main()
            self.assertEqual(stop.exception.code,2,short);self.assertEqual(_snapshot(P),before,short);self.assertEqual(self.manifests(),[])
        out=io.StringIO()
        with mock.patch.object(sys,'argv',['manage.py','skills','own','--dry-run','--drop-workflow-links',str(P)]),contextlib.redirect_stdout(out):
            self.assertEqual(m.main(),0,out.getvalue())
        self.assertIn('remove (',out.getvalue());self.assertEqual(_snapshot(P),before)
    def test_project_given_through_a_symlinked_alias(self):
        P=self.exos();alias=self.base/'alias';os.symlink(P,alias)
        os.remove(P/self.A/'deploy');self.link(self.A,'deploy',str(alias/self.C/'deploy'))     # absolute, spelled through the alias
        self.own('--dry-run',given=alias,expect=0);self.assertNotIn('would exit 1',self.output)
        self.own(given=alias,expect=0,changes=self.std(**{f'{self.A}/deploy':(str(alias/self.C/'deploy'),'../../.claude/skills/deploy')}))
        self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
    def test_runs_that_must_not_write_create_no_folder(self):
        # Each kind of run that writes nothing, in a project whose .agents folder does not exist: it still does not.
        P=self.exos(agents=False);self.git('init','-q')
        self.own('--dry-run',expect=0)
        self.git('config','core.symlinks','false');self.own(expect=3,writes=False);self.git('config','core.symlinks','true')
        self.link(self.C,'bmad-w',str(m.ROOT/'skills/bmad-w'));self.own(expect=1,writes=False);self.assertIn('held (1):',self.output)
        Q=self.base/'plain';Q.mkdir();self.real(self.C,'deploy',Q);self.own('--dry-run',project=Q,expect=0)   # the copy, planned only
        self.assertIn('copy (2):',self.output)
        for project in (P,Q): self.assertFalse(os.path.lexists(project/'.agents'))
        self.assertFalse(os.path.lexists(m.ROOT/'backups'))
    def test_a_special_file_directly_in_a_skill_folder_gives_exit_1(self):
        P=self.exos();self.git('init','-q');self.git('add','_bmad',self.C);self.git('commit','-q','-m','c');os.mkfifo(P/self.A/'pipe')
        self.own('--dry-run',expect=1);self.assertIn('would exit 1: blocked',self.output);self.assertIn(f'{self.A}/pipe (not a file, folder or link)',self.output)
        self.own(expect=1,changes=self.std());self.assertIn('Left for you: blocked',self.output)
    def test_no_link_is_touched_unless_the_record_can_be_made(self):
        import datetime as real
        P=self.exos();(self.base/'elsewhere').mkdir();stamp='20260101-000000-000000'
        class Fixed:
            class datetime:
                now=staticmethod(lambda:real.datetime(2026,1,1))
        def refused():
            with mock.patch.object(m,'datetime',Fixed): self.own(expect=3,writes=False)
            self.assertIn('could not be recorded',self.output);self.assertIn('nothing was changed',self.output)
        (m.ROOT/'backups').mkdir()
        os.symlink(self.base/'elsewhere',m.ROOT/'backups'/stamp);refused();os.remove(m.ROOT/'backups'/stamp)       # this run's folder is a link
        (self.base/'held').mkdir();(self.base/'held/manifest.json').write_text('[]\n')
        os.rename(self.base/'held',m.ROOT/'backups'/stamp);refused()                                               # or is already there
        self.assertEqual((m.ROOT/'backups'/stamp/'manifest.json').read_text(),'[]\n');shutil.rmtree(m.ROOT/'backups')
        real_mkdir=os.mkdir
        def denied(path,*a,**kw):
            if str(path).startswith(str(m.ROOT/'backups')+os.sep): raise PermissionError(13,'Permission denied',str(path))
            return real_mkdir(path,*a,**kw)
        with mock.patch.object(m.os,'mkdir',denied): self.own(expect=3,writes=False)                               # or cannot be made
        self.assertIn('Permission denied',self.output)
        real_open=os.open
        def no_manifest(path,*a,**kw):
            if str(path).endswith('manifest.json'): raise OSError(28,'No space left on device',str(path))
            return real_open(path,*a,**kw)
        with mock.patch.object(m.os,'open',no_manifest): self.own(expect=3,writes=False)                           # or its manifest cannot
        self.assertIn('No space left',self.output);self.assertEqual(os.listdir(m.ROOT/'backups'),[])
        self.assertEqual(self.links(),{self.C:{n:str(m.ROOT/'skills'/n) for n in ('agentic-flow','executable-workflow')},
                                       self.A:dict({n:str(m.ROOT/'skills'/n) for n in ('agentic-flow','executable-workflow','bmad-a','bmad-b')},deploy=str(P/self.C/'deploy'))})
    def test_the_record_is_kept_current_and_printed_if_it_cannot_be_written(self):
        P=self.exos();real_write=os.write;seen=[]
        def write(fd,data):
            seen.append(json.loads(bytes(data)) if bytes(data).lstrip().startswith(b'[') else None)
            if len(seen)>3: raise OSError(28,'No space left on device')
            return real_write(fd,data)
        first=[item['path'] for item in m.plan_own(P)['remove']][:3]                  # the third change is made, and then cannot be recorded
        expected={rel:(str(m.ROOT/'skills'/Path(rel).name),None) for rel in first}
        with mock.patch.object(m.os,'write',write): self.own(expect=1,changes=expected,record=False)
        self.assertEqual([len(s) for s in seen[:3]],[0,1,2])                          # opened empty, then rewritten after each change
        self.assertIn('The record could not be written (No space left on device). The changes made were:',self.output)
        printed=json.loads(self.output.split('The changes made were:\n')[1].split('\n  A step failed')[0])
        self.assertEqual(self.recorded(printed,P),expected)                           # what was printed is the whole difference
        self.assertEqual(len(self.manifests()[0]),2)                                  # the file holds what it held before the failure
    def test_a_lone_blocked_name_gives_exit_1(self):
        P=self.exos();os.remove(P/self.A/'bmad-a');(P/self.A/'bmad-a').write_text('mine')
        self.own('--dry-run',expect=1);self.assertIn('would exit 1: blocked',self.output)
        self.own(expect=1,changes=self.std(**{f'{self.A}/bmad-a':None}));self.assertIn('Left for you: unpaired',self.output)
    def test_a_lone_obstruction_gives_exit_1(self):
        P=self.exos();(self.base/'elsewhere').mkdir();self.link(self.A,'foreign',str(self.base/'elsewhere'))
        self.own('--dry-run',expect=1);self.own(expect=1,changes=self.std());self.assertIn('Left for you: obstruction',self.output)
    def test_each_thing_own_cannot_fix_gives_exit_1(self):
        cases={'nested-outside-link':lambda P:os.symlink('/etc/hosts',P/self.C/'bmad-a/out'),
               'nested-repository':lambda P:(P/self.C/'bmad-a/.git').mkdir(),
               'differs':lambda P:(os.remove(P/self.A/'bmad-b'),self.real(self.A,'bmad-b',P,text='other\n')),
               'inspection-failed':lambda P:os.mkfifo(P/self.C/'bmad-a/pipe')}
        for reason,spoil in cases.items():
            P=self.base/('p-'+reason);P.mkdir();self.exos(P);spoil(P)
            self.own('--dry-run',project=P,expect=1);self.assertIn(f'would exit 1: {reason}',self.output)
            self.own(project=P,expect=1,changes=self.std(P,**({f'{self.A}/bmad-b':None} if reason=='differs' else {})))
            self.assertIn(f'Left for you: {reason}',self.output)
            self.own('--dry-run',project=P,expect=1);self.assertIn(reason,self.output)
    def test_dry_run_prints_the_same_plan_and_writes_nothing(self):
        P=self.exos();whole=_snapshot(P)
        self.own('--dry-run',expect=0);plan=self.output.split('  dry run')[0]
        self.assertEqual(_snapshot(P),whole);self.assertEqual(self.manifests(),[]);self.assertFalse(os.path.lexists(m.ROOT/'backups'))
        self.assertIn('replace (3):',plan);self.assertIn('remove (4):',plan);self.assertIn(f'\n    .agents/skills/bmad-a (was {m.ROOT}/skills/bmad-a)\n',plan)
        self.own(expect=0,changes=self.std());self.assertTrue(self.output.startswith(plan))
    def test_refusals_change_nothing(self):
        P=self.exos();before=_snapshot(P)
        def refused(*flags,project=P,say=''):
            self.own(*flags,project=project,expect=3,writes=False);self.assertIn('skills own refused',self.output);self.assertIn(say,self.output)
            self.assertEqual(len(self.output.strip().splitlines()),1)
        for bad in ('[]','{','["bmad-a","bmad-a"]','["deploy"]','["bmad-a/x"]','["bmad-a",3]','"bmad-a"','['*200000+']'*200000,'\xff'):   # a marker that is no list of names
            (P/m.OWN_MARKER).write_bytes(bad.encode('latin-1'));refused(say=f'{m.OWN_MARKER} ');refused('--dry-run');os.remove(P/m.OWN_MARKER)
        os.symlink(self.base/'gitconfig',P/m.OWN_MARKER);refused(say='is not a regular file');os.remove(P/m.OWN_MARKER)
        (P/m.OWN_MARKER).mkdir();refused(say='is not a regular file');os.rmdir(P/m.OWN_MARKER)
        self.git('init','-q');self.git('config','core.symlinks','false');refused(say='core.symlinks')
        self.git('config','core.symlinks','true');real_scan=os.scandir
        def scan(path):
            if str(path).endswith('.agents/skills'): raise PermissionError(13,'Permission denied')
            return real_scan(path)
        with mock.patch.object(m.os,'scandir',scan): refused(say='could not be read')
        shutil.rmtree(P/'.git');self.assertEqual(_snapshot(P),before)
        (self.base/'elsewhere').mkdir(exist_ok=True)
        for block in (lambda:os.symlink(P/self.C/'bmad-a',m.ROOT/'backups'),lambda:(m.ROOT/'backups').write_text('x')):
            block();refused(say='could not be recorded');refused('--dry-run');os.remove(m.ROOT/'backups')   # a redirected record folder
        self.assertEqual(_snapshot(P),before)
        refused(project=self.base/'missing',say='is not a folder');refused(project=m.HOME,say='home folder')
        blocked=self.base/'blocked';(blocked/'.claude').mkdir(parents=True);os.symlink(self.base,blocked/'.claude/skills')
        refused(project=blocked,say='.claude/skills')
        self.assertEqual(self.manifests(),[]);self.assertFalse(os.path.lexists(m.ROOT/'backups'))
    def test_a_failed_step_is_recorded_as_what_happened_and_a_second_run_finishes(self):
        P=self.exos();real_symlink=os.symlink;was=os.readlink(P/self.A/'bmad-b')
        def fail(text,path,**kw):
            # as the system raises it: the first name is the link's text, the second the link that could not be made
            if str(path).endswith('.agents/skills/bmad-b'): raise OSError(28,'No space left on device',str(text),None,str(path))
            return real_symlink(text,path,**kw)
        gone={f'{f}/{n}':(str(m.ROOT/'skills'/n),None) for f in m.SKILL_FOLDERS for n in ('agentic-flow','executable-workflow')}
        expected=dict(gone,**{f'{self.A}/bmad-a':(str(m.ROOT/'skills/bmad-a'),'../../.claude/skills/bmad-a'),   # what came before it stays done
                              f'{self.A}/bmad-b':(was,None)})                                                  # a removal, as it is on disk
        with mock.patch.object(m.os,'symlink',fail): self.own(expect=1,changes=expected)    # deploy, which came after, was not attempted
        self.assertIn('A step failed (replace .agents/skills/bmad-b: No space left on device)',self.output);self.assertNotIn('Next:',self.output)
        self.assertFalse(os.path.lexists(P/self.A/'bmad-b'))                        # removed, and the new link could not be made
        self.assertEqual(self.recorded(self.manifests()[0],P),expected)             # the record: all of it and no more
        self.assertEqual(self.manifests()[0][-1],{'path':str(P/self.A/'bmad-b'),'existed':True,'symlink':was,'removed':True})
        self.own(expect=0,changes={f'{self.A}/bmad-b':(None,'../../.claude/skills/bmad-b'),
                                   f'{self.A}/deploy':(str(P/self.C/'deploy'),'../../.claude/skills/deploy')})
        self.assertEqual(self.links(),{self.C:{},self.A:self.PAIRED})
    def test_committed_result_works_in_a_worktree_and_a_clone_without_the_workflow(self):
        P=self.exos();self.git('init','-q')
        self.git('add','_bmad',*[f'{self.C}/{n}' for n in ('bmad-a','bmad-b','deploy')]);self.git('commit','-q','-m','the project as it was')
        self.own(expect=0,changes=self.std())
        self.git('add',self.C,self.A);self.git('commit','-q','-m','own its skills')
        self.check(expect=[])
        tree=self.base/'tree';clone=self.base/'clone'
        self.git('worktree','add','-q',str(tree),'-b','side');self.git('clone','-q',str(P),str(clone),cwd=self.base)
        second=self.base/'wf-second';os.rename(m.ROOT,second);m.ROOT=second            # the first workflow folder is gone
        for where,admin in ((tree,[P/'.git']),(clone,[clone/'.git'])):
            for name in ('bmad-a','bmad-b','deploy'):
                for folder in m.SKILL_FOLDERS:
                    self.assertTrue((where/folder/name/'SKILL.md').is_file(),(where,folder,name))
                self.assertTrue(os.access(where/self.A/name/'scripts/run.sh',os.X_OK))
            modes=self.git('ls-files','-s',cwd=where).stdout.splitlines()
            for line in (l for l in modes if l.startswith('120000')):
                self.assertFalse(os.readlink(where/line.split('\t')[1]).startswith('/'),line)
            self.check(where,admin=admin,expect=[])
    def test_through_both_commands(self):
        P=self.exos();self.git('init','-q')
        for folder,name in [(f,n) for f in m.SKILL_FOLDERS for n in ('agentic-flow','executable-workflow','bmad-a','bmad-b')]:
            if (P/folder/name).is_symlink():       # the child process runs the real workflow folder, so the links point there
                os.remove(P/folder/name);os.symlink(SOURCE/'skills'/name,P/folder/name)
        for launch in ((str(SOURCE/'manage.py'),),(str(SOURCE.parent/'setup/afp.py'),'workflow'),(str(SOURCE.parent/'setup/afp.py'),'workflow','--')):
            run=self.command(*launch,'skills','own','--dry-run',str(self.project));self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            self.assertIn('dry run: nothing was written',run.stdout)
            refused=self.command(*launch,'skills','own',str(self.base/'missing'));self.assertEqual(refused.returncode,3,refused.stdout)
        empty=self.base/'empty';empty.mkdir()
        for launch in ((str(SOURCE/'manage.py'),),(str(SOURCE.parent/'setup/afp.py'),'workflow')):   # the copy of the shipped set, planned only
            run=self.command(*launch,'skills','own','--dry-run',str(empty),project=empty);self.assertEqual(run.returncode,0,run.stdout+run.stderr)
            self.assertIn('copy (77):',run.stdout);self.assertIn('write the licence notice',run.stdout);self.assertEqual(os.listdir(empty),[])
        self.assertIn('skills own PROJECT',subprocess.run([sys.executable,str(SOURCE.parent/'setup/afp.py'),'workflow'],capture_output=True,text=True,env=self.child_env()).stdout)
    def test_documents_describe_the_command(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            self.assertIn('skills own',text);self.assertIn('--dry-run',text);self.assertIn('--drop-workflow-links',text)
            self.assertNotIn('planned `skills own`',text)
        self.assertIn('\n146. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())


# ---- Story 0d2b: `skills own` copies the workflow's skills into a project that has none ----
class SkillsOwnCopy(SkillsCase):
    C='.claude/skills';A='.agents/skills'
    NOTICE='## BMAD Method and its modules (MIT)\n\nCopyright BMAD.\nPermission text.\n'
    FILES={'SKILL.md':0o644,'resources/r1.md':0o644,'scripts/run.sh':0o755}
    links=SkillsOwn.links;difference=SkillsOwn.difference
    def manifests(self):
        store=m.ROOT/'backups'
        return [json.loads((store/n/'manifest.json').read_text()) for n in sorted(os.listdir(store))] if store.is_dir() and not store.is_symlink() else []
    def sha(self,path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    def text(self,value,mode=0o644): return ('file',mode,hashlib.sha256(value.encode()).hexdigest())
    def linked(self,project=None,names=('bmad-a','bmad-b')):
        # As init leaves a project with nothing of BMAD its own: workflow links in both folders, one skill of its own.
        P=project or self.project
        for folder in m.SKILL_FOLDERS:
            for name in (*names,'agentic-flow','executable-workflow'): self.link(folder,name,str(m.ROOT/'skills'/name),P)
        self.real(self.C,'deploy',P);self.link(self.A,'deploy',str(P/self.C/'deploy'),P)
        (P/'_bmad').mkdir(exist_ok=True);(P/'_bmad/config.toml').write_text('[core]\n')
        return P
    # what a run changes, written out from the fixtures: path -> (before, after), in the snapshot's terms
    def tree(self,top,name,files=None):
        out={top:(None,('dir',0o755))}
        for rel,mode in (files or self.FILES).items():
            for parent in list(Path(rel).parents)[:-1]: out[f'{top}/{parent}']=(None,('dir',0o755))
            out[f'{top}/{rel}']=(None,('file',mode,self.sha(m.ROOT/'skills'/name/rel)))
        return out
    def copied(self,name,was=True,pair=True,files=None):
        link=('link',str(m.ROOT/'skills'/name)) if was else None
        out=self.tree(f'{self.A}/{name}',name,files);out[f'{self.A}/{name}']=(link,('dir',0o755))
        if pair: out[f'{self.C}/{name}']=(link,('link',f'../../.agents/skills/{name}'))
        return out
    def rest(self,P=None,notice=True):
        P=P or self.project
        out={f'{f}/{n}':(('link',str(m.ROOT/'skills'/n)),None) for f in m.SKILL_FOLDERS for n in ('agentic-flow','executable-workflow')}
        out[f'{self.A}/deploy']=(('link',str(P/self.C/'deploy')),('link','../../.claude/skills/deploy'))
        if notice: out[m.NOTICE]=(None,self.text(self.NOTICE))
        return out
    def marker(self,names=('bmad-a','bmad-b')): return {m.OWN_MARKER:(None,self.text(json.dumps(sorted(names),indent=1)+'\n'))}
    def whole(self,P=None,names=('bmad-a','bmad-b')):
        out=self.rest(P)
        for name in names: out.update(self.copied(name))
        return out
    def claims(self,diff,after,aside=()):
        # What the record must hold for this difference, worked out from the disk alone.
        out=[]
        for rel,(was,now) in diff.items():
            parts=Path(rel).parts
            if rel in aside: out.append(('moved',rel));continue
            if len(parts)!=3 or '/'.join(parts[:2]) not in m.SKILL_FOLDERS or parts[2].startswith('.'): continue
            if rel==m.NOTICE: out.append(('notice',rel));continue
            if was and was[0]=='link' and (now is None or now[0]=='dir'): out.append(('removed',rel,was[1]))
            if now and now[0]=='dir': out.append(('folder',rel,sum(1 for k,v in after.items() if k.startswith(rel+'/') and v[0]=='file')))
            elif was and was[0]=='link' and now and now[0]=='link': out.append(('replaced',rel,was[1],now[1]))
            elif was is None and now and now[0]=='link': out.append(('created',rel,now[1]))
        return sorted(out)
    def recorded(self,changes,P):
        out=[]
        for c in changes:
            rel=os.path.relpath(c['path'],P)
            if 'moved' in c: out.append(('moved',rel))
            elif c.get('notice'): out.append(('notice',rel))
            elif 'folder' in c: out.append(('folder',rel,c['folder']))
            elif c.get('removed'): out.append(('removed',rel,c['symlink']))
            elif 'symlink' in c: out.append(('replaced',rel,c['symlink'],c['link']))
            else: out.append(('created',rel,c['link']))
        return sorted(out)
    def source_tree(self,source,top):
        # A copy of `source` at `top` as the difference must show it, from a walk the test makes itself.
        out={top:(None,('dir',0o755))}
        for folder,dirs,files in os.walk(source):
            dirs[:]=[d for d in dirs if d!='__pycache__'];rel=os.path.relpath(folder,source);here=top if rel=='.' else f'{top}/{rel}'
            for d in dirs: out[f'{here}/{d}']=(None,('dir',0o755))
            for f in files:
                if f.endswith('.pyc') or f=='.DS_Store': continue
                out[f'{here}/{f}']=(None,('file',0o755 if os.stat(Path(folder)/f).st_mode&0o100 else 0o644,self.sha(Path(folder)/f)))
        return out
    def go(self,*flags,project=None,expect=None,changes=None,record=True,aside=(),same_as=None,links_as_found=False):
        # Runs the command with the whole project, a sentinel outside it and the record folder compared before and
        # after. `changes` is the whole difference expected ({} for a run that must not write); `same_as` instead
        # gives a project the result must equal path for path. The record must hold that difference and no more.
        P=Path(project or self.project);sentinel=self.base/'elsewhere';sentinel.mkdir(exist_ok=True);(sentinel/'keep').write_text('k')
        before=_snapshot(P);outside=_snapshot(sentinel);had=len(self.manifests());store=_snapshot(m.ROOT/'backups')
        if links_as_found:   # links made by init: their text is the machine's; the test states what becomes of each
            changes={rel:((before[rel] if was and was[0]=='link' else was),now) for rel,(was,now) in changes.items()}
        out=io.StringIO();argv=['manage.py','skills','own',*flags,str(P)]
        with contextlib.redirect_stdout(out),mock.patch.object(sys,'argv',argv): code=m.main()
        self.output=out.getvalue();after=_snapshot(P);self.diff=self.difference(before,after)
        self.assertEqual(outside,_snapshot(sentinel),self.output)
        if same_as is not None: self.assertEqual(after,_snapshot(same_as),self.output)
        else: self.assertEqual(self.diff,changes,self.output)
        new=self.manifests()[had:];self.assertLessEqual(len(new),1)
        if not self.diff: self.assertEqual((new,self.difference(store,_snapshot(m.ROOT/'backups'))),([],{}),self.output)
        if record: self.assertEqual(self.recorded([c for one in new for c in one],P),self.claims(self.diff,after,aside),self.output)
        if expect is not None: self.assertEqual(code,expect,self.output)
        return code
    def clean(self,name='clean'):
        # The same start in a second project, run once without interruption: what every resumed run must end as.
        Q=self.base/name;Q.mkdir();self.linked(Q);self.go(project=Q,expect=0,changes=self.whole(Q));return Q

    def test_a_project_as_init_leaves_it_gets_the_whole_set(self):
        P=self.linked()
        self.go('--dry-run',expect=0,changes={})
        for line in ('copy (2):',f'    {self.A}/bmad-a (3 files)','replace (3):','remove (6):',f'    {self.A}/bmad-a (was {m.ROOT}/skills/bmad-a)',f'write the licence notice: {m.NOTICE}','dry run: nothing was written'):
            self.assertIn(line,self.output)
        plan=self.output.split('  dry run')[0]
        self.go(expect=0,changes=self.whole());self.assertTrue(self.output.startswith(plan))
        self.assertEqual(self.links(),{self.C:{'bmad-a':'../../.agents/skills/bmad-a','bmad-b':'../../.agents/skills/bmad-b'},self.A:{'deploy':'../../.claude/skills/deploy'}})
        self.assertEqual((P/m.NOTICE).read_text(),self.NOTICE);self.assertFalse(os.path.lexists(P/m.OWN_MARKER))
        self.assertIn('Next: git -C',self.output);self.assertIn(f'add {self.C} {self.A} _bmad',self.output);self.assertNotIn('Left for you',self.output)
        order=[(os.path.relpath(c['path'],P),'folder' in c) for c in self.manifests()[0]][:3]     # a link that becomes a folder: two entries, in order
        self.assertEqual(order,[(f'{self.A}/bmad-a',False),(f'{self.A}/bmad-a',True),(f'{self.C}/bmad-a',False)])
        self.go(expect=0,changes={});self.assertIn('nothing to change',self.output);self.assertEqual(len(self.manifests()),1)   # the second run
        self.go('--drop-workflow-links','--set-aside-temporaries',expect=0,changes={})
    def test_an_empty_project_gets_the_whole_set_and_the_flags_change_nothing(self):
        for index,flags in enumerate(((),('--drop-workflow-links',),('--set-aside-temporaries',))):
            P=self.base/f'empty{index}';P.mkdir()
            changes={rel:(None,('dir',0o755)) for rel in ('.agents','.agents/skills','.claude','.claude/skills')}
            for name in ('bmad-a','bmad-b'): changes.update(self.copied(name,was=False))
            changes[m.NOTICE]=(None,self.text(self.NOTICE))
            self.go(*flags,project=P,expect=0,changes=changes);self.assertIn(f'add {self.C} {self.A}, commit',self.output)
    def test_the_copy_is_exact_whatever_the_umask(self):
        src=m.ROOT/'skills/bmad-a'
        (src/'x.pyc').write_text('c');(src/'.DS_Store').write_text('d');(src/'__pycache__').mkdir();(src/'__pycache__/deep.py').write_text('p')
        os.symlink('/etc/hosts',src/'__pycache__/out');(src/'empty/inner').mkdir(parents=True);(src/'resources/tool').write_text('t');(src/'resources/tool').chmod(0o700)
        (src/'SKILL.md').chmod(0o600);(src/'scripts/run.sh').chmod(0o775)
        P=self.base/'bare';P.mkdir();old=os.umask(0o077)
        try:
            files=dict(self.FILES,**{'resources/tool':0o755})
            changes={rel:(None,('dir',0o755)) for rel in ('.agents','.agents/skills','.claude','.claude/skills',f'{self.A}/bmad-a/empty',f'{self.A}/bmad-a/empty/inner')}
            changes.update(self.copied('bmad-a',was=False,files=files));changes.update(self.copied('bmad-b',was=False));changes[m.NOTICE]=(None,self.text(self.NOTICE))
            self.go(project=P,expect=0,changes=changes)
        finally: os.umask(old)
        self.assertIn(f'{self.A}/bmad-a (4 files)',self.output)
    def test_all_or_nothing_every_obstacle_is_named(self):
        P=self.linked(names=('bmad-a','bmad-b','bmad-c','bmad-d','bmad-e'))
        for name in ('bmad-c','bmad-d','bmad-e'): self.skill(m.ROOT/'skills'/name)
        os.symlink('/etc/hosts',m.ROOT/'skills/bmad-a/resources/out')                 # a source holding a link
        os.remove(P/self.A/'bmad-b');(P/self.A/'bmad-b').write_text('mine')           # a name taken by a file
        os.remove(P/self.C/'bmad-c');self.link(self.C,'bmad-c',str(self.base/'elsewhere'))   # and by a link that leads elsewhere
        (m.ROOT/'skills/bmad-x').write_text('not a folder');os.remove(m.ROOT/'skills/bmad-d/SKILL.md')
        (P/self.A/'.own-tmp-bmad-e').mkdir()
        os.remove(P/self.C/'bmad-d');(P/self.C/'bmad-d').write_text('mine');(P/self.A/'.own-tmp-bmad-d').mkdir()   # one name, three things wrong
        (P/m.NOTICE).mkdir()
        for flags in ((),('--dry-run',)):
            self.go(*flags,expect=3,changes={})
            for say in ('nothing was changed. 9 things to see to',f'{self.C}/bmad-d is taken (not a skill)',f'{self.A}/.own-tmp-bmad-d exists',f'{m.NOTICE} is not a regular file',"the workflow's skill bmad-a holds a symlink (resources/out)",f'{self.A}/bmad-b is taken (not a skill)',
                        f'{self.C}/bmad-c is taken (obstruction)',"the workflow's skill bmad-d has no regular SKILL.md","the workflow's skill bmad-x is not a real folder",
                        f'{self.A}/.own-tmp-bmad-e exists and no interrupted copy is on record (--set-aside-temporaries'): self.assertIn(say,self.output)
            self.assertNotIn('abandoned',self.output)
        self.assertFalse(os.path.lexists(m.ROOT/'backups'))
    def test_each_reason_a_source_cannot_be_copied(self):
        P=self.linked();src=m.ROOT/'skills/bmad-b'
        def refused(say):
            self.go(expect=3,changes={});self.assertIn(f"skills own refused: the workflow's skill {say}",self.output);self.assertEqual(len(self.output.strip().splitlines()),1)
        os.mkfifo(src/'pipe');refused('bmad-b holds a special file (pipe)');os.remove(src/'pipe')
        (src/'resources/.git').mkdir();refused('bmad-b holds a repository (resources/.git)');os.rmdir(src/'resources/.git')
        (src/'.git').write_text('gitdir: x');refused('bmad-b holds a repository (.git)');os.remove(src/'.git')
        os.symlink('r1.md',src/'resources/x.pyc');refused('bmad-b holds a symlink (resources/x.pyc)');os.remove(src/'resources/x.pyc')   # a link is never a cache name
        os.rename(src/'SKILL.md',src/'real.md');os.symlink('real.md',src/'SKILL.md');refused('bmad-b has no regular SKILL.md');os.remove(src/'SKILL.md');os.rename(src/'real.md',src/'SKILL.md')
        real_open=os.open
        def closed(path,*a,**kw):
            if str(path).endswith('bmad-b/scripts/run.sh'): raise PermissionError(13,'Permission denied',str(path))
            return real_open(path,*a,**kw)
        with mock.patch.object(m.os,'open',closed): refused('bmad-b holds a file that cannot be read (scripts/run.sh: Permission denied)')
        real_scan=os.scandir
        def unlisted(path):
            if str(path).endswith('bmad-b/resources'): raise PermissionError(13,'Permission denied',str(path))
            return real_scan(path)
        with mock.patch.object(m.os,'scandir',unlisted): refused('bmad-b holds a folder that cannot be read (resources: Permission denied)')
        long='bmad-'+'x'*200;self.skill(m.ROOT/'skills'/long);refused(f'{long} has a name that cannot be used');shutil.rmtree(m.ROOT/'skills'/long)
        self.skill(m.ROOT/'skills/bmad-b\\c');refused('bmad-b\\c has a name that cannot be used');shutil.rmtree(m.ROOT/'skills/bmad-b\\c')
        self.go(expect=0,changes=self.whole())
    def test_the_other_refusals(self):
        P=self.linked()
        def refused(say,*flags):
            for extra in ((),('--dry-run',)):
                self.go(*flags,*extra,expect=3,changes={});self.assertIn('skills own refused: '+say,self.output);self.assertEqual(len(self.output.strip().splitlines()),1)
        notices=self.base/'THIRD_PARTY_NOTICES.md';kept=notices.read_text()
        notices.write_text('# Notices\n\n## Other\n');refused('the licence notice cannot be read');os.remove(notices);refused('the licence notice cannot be read');notices.write_text(kept)
        (P/m.NOTICE).mkdir();refused(f'{m.NOTICE} is not a regular file');os.rmdir(P/m.NOTICE)
        os.symlink(self.base/'gitconfig',P/m.NOTICE);refused(f'{m.NOTICE} is not a regular file');os.remove(P/m.NOTICE)
        self.real(self.C,'BMAD-NOTICE.md');refused(f'{m.NOTICE_TWIN} is in the way');shutil.rmtree(P/m.NOTICE_TWIN)
        for rel in (m.OWN_NEW,m.NOTICE_NEW):
            (P/rel).mkdir();refused(f'{rel} is not a regular file');os.rmdir(P/rel)
            os.symlink(self.base/'gitconfig',P/rel);refused(f'{rel} is not a regular file');os.remove(P/rel)
        kept=self.base/'kept';os.rename(m.ROOT/'skills',kept);refused("the workflow's skills folder is a symlink or not a folder")
        os.symlink(kept,m.ROOT/'skills');refused("the workflow's skills folder is a symlink or not a folder");os.remove(m.ROOT/'skills')   # never read through a link
        (m.ROOT/'skills').mkdir();self.skill(m.ROOT/'skills/agentic-flow');refused('the workflow has no BMAD skills to copy')
        (P/m.NOTICE).mkdir();self.go(expect=3,changes={})                                         # an empty set does not hide what else is wrong
        for say in ('2 things to see to','the workflow has no BMAD skills to copy',f'{m.NOTICE} is not a regular file'): self.assertIn(say,self.output)
        os.rmdir(P/m.NOTICE);shutil.rmtree(m.ROOT/'skills');os.rename(kept,m.ROOT/'skills')
        (R:=self.base/'marked').mkdir();self.linked(R);(R/m.OWN_MARKER).write_text('["bmad-a"]');os.rename(m.ROOT/'skills',kept);os.symlink(kept,m.ROOT/'skills')
        self.go(project=R,expect=3,changes={});self.assertIn("the workflow's skills folder is a symlink or not a folder",self.output)   # a resume too
        os.remove(m.ROOT/'skills');os.rename(kept,m.ROOT/'skills')
        real_mkdir=os.mkdir
        def denied(path,*a,**kw):
            if str(path).startswith(str(m.ROOT/'backups')): raise PermissionError(13,'Permission denied',str(path))
            return real_mkdir(path,*a,**kw)
        with mock.patch.object(m.os,'mkdir',denied): self.go(expect=3,changes={})
        self.assertIn('could not be recorded',self.output);self.assertIn('nothing was changed',self.output)
        self.assertEqual(self.base/'gitconfig' and (self.base/'gitconfig').read_text(),'')
        self.go(expect=0,changes=self.whole())
    def test_a_plan_names_every_skill_however_many(self):
        names=[f'bmad-n{i:02d}' for i in range(12)]
        for name in names: self.skill(m.ROOT/'skills'/name)
        P=self.linked(names=('bmad-a','bmad-b',*names));(P/self.A/'.own-tmp-other').mkdir();(P/self.A/'.own-tmp-other/mine').write_text('m')
        changes=self.whole(names=('bmad-a','bmad-b',*names))
        for flags,expected in ((('--dry-run',),{}),((),changes)):
            self.go(*flags,expect=0,changes=expected)
            self.assertIn('copy (14):',self.output);self.assertIn('replace (15):',self.output);self.assertIn('remove (18):',self.output)
            for name in names:
                self.assertIn(f'\n    {self.A}/{name} (3 files)\n',self.output);self.assertIn(f'\n    {self.C}/{name} (was {m.ROOT}/skills/{name})\n',self.output)
                self.assertIn(f'\n    {self.A}/{name} (was {m.ROOT}/skills/{name})\n',self.output)
            self.assertIn(f"left as it is: {self.A}/.own-tmp-other (not this command's; git add would include it)",self.output)   # D14: not ours, and said
    # ---- interruption: a first run stopped at one step, then a plain second run ----
    def interrupted(self,patches,first,marker=True,record=True):
        P=self.linked();Q=self.clean()
        with contextlib.ExitStack() as stack:
            for name,replacement in patches.items(): stack.enter_context(mock.patch.object(m.os,name,replacement))
            self.go(expect=1,changes=first,record=record)
        self.assertEqual(os.path.lexists(P/m.OWN_MARKER),marker);self.assertIn('A step failed (',self.output);self.assertNotIn('Next:',self.output)
        said=self.output
        self.go(expect=0,same_as=Q);self.assertFalse(os.path.lexists(P/m.OWN_MARKER));self.assertIn('Next: git -C',self.output)
        return said
    def failing(self,function,suffix,error=28):
        real=getattr(os,function)
        def fail(*args,**kw):
            target=str(args[1] if function in ('rename','symlink') else args[0])
            if target.endswith(suffix): raise OSError(error,os.strerror(error),target)
            return real(*args,**kw)
        return {function:fail}
    def test_the_marker_cannot_be_written(self):
        said=self.interrupted(self.failing('open','.own-in-progress.new'),{},marker=False)
        self.assertIn(f'A step failed (write {m.OWN_MARKER}: No space left on device)',said)
    def test_the_marker_cannot_be_put_in_place(self):
        self.interrupted(self.failing('rename','.own-in-progress'),{m.OWN_NEW:(None,self.text(json.dumps(['bmad-a','bmad-b'],indent=1)+'\n'))},marker=False)
    def test_the_copy_of_the_second_skill_fails_part_way(self):
        first=dict(self.marker(),**self.copied('bmad-a'))
        said=self.interrupted(self.failing('open','.own-tmp-bmad-b/scripts/run.sh'),first)
        self.assertIn(f'A step failed (copy {self.A}/bmad-b: No space left on device)',said)
        self.assertFalse(os.path.lexists(self.project/self.A/'.own-tmp-bmad-b'))
    def test_the_second_skill_cannot_be_put_in_place_after_its_link_was_removed(self):
        first=dict(self.marker(),**self.copied('bmad-a'));first.update(self.tree(f'{self.A}/.own-tmp-bmad-b','bmad-b'))
        first[f'{self.A}/bmad-b']=(('link',str(m.ROOT/'skills/bmad-b')),None)
        said=self.interrupted(self.failing('rename','.agents/skills/bmad-b'),first)
        self.assertIn(f'A step failed (rename {self.A}/bmad-b: No space left on device)',said)
    def test_the_paired_link_of_the_second_skill_fails(self):
        first=dict(self.marker(),**self.copied('bmad-a'));first.update(self.copied('bmad-b'))
        first[f'{self.C}/bmad-b']=(('link',str(m.ROOT/'skills/bmad-b')),None)
        said=self.interrupted(self.failing('symlink','.claude/skills/bmad-b'),first)
        self.assertIn(f'A step failed (replace {self.C}/bmad-b: No space left on device)',said)
    def test_a_workflow_link_cannot_be_removed(self):
        first=dict(self.marker(),**self.copied('bmad-a'));first.update(self.copied('bmad-b'))
        said=self.interrupted(self.failing('unlink','.claude/skills/agentic-flow',error=13),first)
        self.assertIn(f'A step failed (remove {self.C}/agentic-flow: Permission denied)',said)
    def test_the_notice_fails_after_part_of_it_was_written(self):
        real_open,real_write=os.open,os.write;seen={}
        def opened(path,*a,**kw):
            handle=real_open(path,*a,**kw)
            if str(path).endswith('.BMAD-NOTICE.md.new'): seen['notice']=handle
            return handle
        def write(handle,data):
            if handle==seen.get('notice'):
                if seen.get('once'): raise OSError(28,'No space left on device')
                seen['once']=True;return real_write(handle,bytes(data)[:10])
            return real_write(handle,data)
        first=dict(self.marker(),**self.whole());del first[m.NOTICE];first[m.NOTICE_NEW]=(None,self.text(self.NOTICE[:10],0o600))
        said=self.interrupted({'open':opened,'write':write},first)
        self.assertIn(f'A step failed (write {m.NOTICE}: No space left on device)',said)
        self.assertEqual((self.project/m.NOTICE).read_text(),self.NOTICE)
    def test_the_marker_cannot_be_removed(self):
        said=self.interrupted(self.failing('unlink','.own-in-progress',error=13),dict(self.marker(),**self.whole()))
        self.assertIn(f'A step failed (remove {m.OWN_MARKER}: Permission denied)',said)
    def test_the_record_cannot_be_updated_after_the_first_folder(self):
        real_open,real_write=os.open,os.write;seen={'writes':0}
        def opened(path,*a,**kw):
            handle=real_open(path,*a,**kw)
            if str(path).endswith('manifest.json'): seen['record']=handle
            return handle
        def write(handle,data):
            if handle==seen.get('record'):
                seen['writes']+=1
                if seen['writes']>2: raise OSError(28,'No space left on device')    # the list at the start, the removal; then no more
            return real_write(handle,data)
        P=self.project;first=dict(self.marker(),**self.copied('bmad-a',pair=False))
        said=self.interrupted({'open':opened,'write':write},first,record=False)
        self.assertIn('The record could not be written (No space left on device). The changes made were:',said)
        printed=json.loads(said.split('The changes made were:\n')[1].split('\n  A step failed')[0])
        link=str(m.ROOT/'skills/bmad-a')
        self.assertEqual(self.recorded(printed,P),[('folder',f'{self.A}/bmad-a',3),('removed',f'{self.A}/bmad-a',link)])   # the printed record is the whole of it
        self.assertEqual(self.recorded(self.manifests()[1],P),[('removed',f'{self.A}/bmad-a',link)])                         # the file: as far as it got
    def test_a_killed_run_is_finished_and_only_its_own_leftovers_go(self):
        P=self.linked();Q=self.clean()
        (P/m.OWN_MARKER).write_text('["bmad-b", "bmad-a"]')
        os.remove(P/self.A/'bmad-a');self.real(self.A,'bmad-a')                                  # real, not yet paired
        left=P/self.A/'.own-tmp-bmad-b';(left/'scripts').mkdir(parents=True);(left/'SKILL.md').write_text('half');os.symlink(self.base/'elsewhere',left/'out')
        (P/self.A/'.own-tmp-other').mkdir();(P/self.A/'.own-tmp-other/mine').write_text('m')
        other=_snapshot(P/self.A/'.own-tmp-other')
        self.go('--dry-run',expect=0,changes={})
        for line in ('delete (1):',f'    {self.A}/.own-tmp-bmad-b (left by the interrupted copy)','copy (1):','finish the interrupted copy of 2 skill(s)',f'left as it is: {self.A}/.own-tmp-other'):
            self.assertIn(line,self.output)
        shutil.copytree(P/self.A/'.own-tmp-other',Q/self.A/'.own-tmp-other')                    # the uninterrupted run, plus what is not the command's
        self.go(expect=0,same_as=Q)
        self.assertEqual(_snapshot(P/self.A/'.own-tmp-other'),other);self.assertIn(f'left as it is: {self.A}/.own-tmp-other',self.output)
        self.assertEqual(self.diff[f'{self.C}/bmad-a'],(('link',str(m.ROOT/'skills/bmad-a')),('link','../../.agents/skills/bmad-a')))
    def test_resume_edge_cases(self):
        P=self.linked();Q=self.clean()
        for name in ('bmad-a','bmad-b'): os.remove(P/self.A/name);self.real(self.A,name)
        (P/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]');kept=self.base/'kept';os.rename(m.ROOT/'skills/bmad-a',kept)   # every name done; one source gone
        self.go('--dry-run',expect=0,changes={});self.assertNotIn('copy (',self.output)
        (P/self.A/'.own-tmp-bmad-a').write_text('x');self.go(expect=3,changes={});self.assertIn(f'{self.A}/.own-tmp-bmad-a is not a folder',self.output)   # of a done name, too
        os.remove(P/self.A/'.own-tmp-bmad-a');(P/self.A/'.own-tmp-bmad-a').mkdir();(P/self.A/'.own-tmp-bmad-a/half').write_text('h')
        self.go('--dry-run',expect=0,changes={});self.assertIn(f'    {self.A}/.own-tmp-bmad-a (left by the interrupted copy)',self.output)
        self.go(expect=0,same_as=Q);self.assertFalse(os.path.lexists(P/m.OWN_MARKER));os.rename(kept,m.ROOT/'skills/bmad-a')
        R=self.base/'gone';R.mkdir();self.linked(R);(R/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]')
        os.rename(m.ROOT/'skills/bmad-b',kept)
        self.go(project=R,expect=3,changes={})                                                    # to copy, and its source is gone
        for say in ("the workflow's skill bmad-b is not a real folder",f'the interrupted copy can be abandoned by deleting {m.OWN_MARKER}'): self.assertIn(say,self.output)
        os.rename(kept,m.ROOT/'skills/bmad-b')
        os.remove(R/self.C/'bmad-b');self.real(self.C,'bmad-b',R);os.remove(R/self.A/'bmad-b')    # real only in .claude/skills
        self.go(project=R,expect=3,changes={});self.assertIn(f'{self.C}/bmad-b is taken (real)',self.output)
        shutil.rmtree(R/self.C/'bmad-b');(R/self.A/'.own-tmp-bmad-b').write_text('x')             # its temporary is not a folder
        self.go(project=R,expect=3,changes={});self.assertIn(f'{self.A}/.own-tmp-bmad-b is not a folder',self.output)
        os.remove(R/self.A/'.own-tmp-bmad-b');os.remove(R/m.OWN_MARKER)                           # abandoned: the copy starts over
        changes=self.whole(R);changes[f'{self.A}/bmad-b']=(None,('dir',0o755));changes[f'{self.C}/bmad-b']=(None,('link','../../.agents/skills/bmad-b'))
        self.go(project=R,expect=0,changes=changes)
    def test_a_marker_in_a_project_with_its_own_skills_copies_what_it_lists(self):
        P=self.linked();os.remove(P/self.A/'bmad-a');os.remove(P/self.C/'bmad-a');self.real(self.C,'bmad-a')   # owns bmad-a; a marker names bmad-b
        (P/m.OWN_MARKER).write_text('["bmad-b"]')
        changes=self.rest();changes.update(self.copied('bmad-b'));changes[f'{self.A}/bmad-a']=(None,('link','../../.claude/skills/bmad-a'))
        changes[m.OWN_MARKER]=(self.text('["bmad-b"]'),None)
        self.go(expect=0,changes=changes)
    def test_other_workflow_bmad_links_go_without_a_flag_in_a_copy_and_in_a_resume(self):
        gone=(('link',str(m.ROOT/'skills/bmad-old')),None)
        P=self.linked()
        for folder in m.SKILL_FOLDERS: self.link(folder,'bmad-old',str(m.ROOT/'skills/bmad-old'))   # the workflow no longer ships it
        self.go(expect=0,changes=dict(self.whole(),**{f'{self.C}/bmad-old':gone,f'{self.A}/bmad-old':gone}))
        self.assertNotIn('held',self.output)
        R=self.base/'resumed';R.mkdir();self.linked(R);(R/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]')
        for folder in m.SKILL_FOLDERS: self.link(folder,'bmad-old',str(m.ROOT/'skills/bmad-old'),R)
        changes=dict(self.whole(R),**{f'{self.C}/bmad-old':gone,f'{self.A}/bmad-old':gone});changes[m.OWN_MARKER]=(self.text('["bmad-a","bmad-b"]'),None)
        self.go(project=R,expect=0,changes=changes);self.assertNotIn('held',self.output)
    def test_a_special_file_named_like_a_temporary(self):
        P=self.linked();os.mkfifo(P/self.A/'.own-tmp-bmad-a')                       # a listed name's: set aside, so not in the way
        changes=self.whole();changes[f'{self.A}/.own-tmp-bmad-a']=(('special',),None)
        self.go('--dry-run','--set-aside-temporaries',expect=0,changes={});self.assertNotIn('blocked',self.output)
        self.go('--set-aside-temporaries',expect=0,changes=changes,aside=[f'{self.A}/.own-tmp-bmad-a'])
        self.go(expect=0,changes={})
        R=self.base/'other';R.mkdir();self.linked(R);os.mkfifo(R/self.A/'.own-tmp-other')   # not a listed name's: a special file like any other
        self.go('--dry-run',project=R,expect=1,changes={});self.assertIn('would exit 1: blocked',self.output)
        self.go(project=R,expect=1,changes=self.whole(R));self.assertIn('Left for you: blocked',self.output)
        self.go(project=R,expect=1,changes={});self.assertIn('Left for you: blocked',self.output)    # and the same on an unchanged second run
    def test_a_name_that_differs_only_in_case_from_a_temporary_is_refused(self):
        P=self.linked();(P/self.A/'.own-tmp-BMAD-a').mkdir();(P/self.A/'.own-tmp-BMAD-a/mine').write_text('m')
        say=f'{self.A}/.own-tmp-BMAD-a differs only in case from {self.A}/.own-tmp-bmad-a, which this copy needs'
        for flags in ((),('--set-aside-temporaries',),('--dry-run',)):
            self.go(*flags,expect=3,changes={});self.assertIn(say,self.output)
        (P/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]')                                   # in a resume it is never taken for the run's own leftover
        self.go(expect=3,changes={});self.assertIn(say,self.output);self.assertIn('abandoned by deleting',self.output)
        self.assertEqual((P/self.A/'.own-tmp-BMAD-a/mine').read_text(),'m')
    def test_a_folder_that_appears_where_the_copy_goes_is_not_cleaned_up(self):
        P=self.linked();real=os.mkdir
        def mkdir(path,*a,**kw):
            if str(path).endswith('.own-tmp-bmad-b'):                                         # someone else gets there first
                real(path);(Path(path)/'theirs').write_text('t');raise FileExistsError(17,'File exists',str(path))
            return real(path,*a,**kw)
        first=dict(self.marker(),**self.copied('bmad-a'))
        first[f'{self.A}/.own-tmp-bmad-b']=(None,('dir',0o755));first[f'{self.A}/.own-tmp-bmad-b/theirs']=(None,self.text('t'))
        with mock.patch.object(m.os,'mkdir',mkdir): self.go(expect=1,changes=first)
        self.assertIn(f'A step failed (copy {self.A}/bmad-b: File exists)',self.output)
    def test_everything_in_the_way_is_named_at_once(self):
        P=self.linked();self.git('init','-q');self.git('config','core.symlinks','false');(P/m.NOTICE).mkdir()
        (P/self.A/'.own-tmp-bmad-a').mkdir();(m.ROOT/'backups').write_text('x')
        for marker in (False,True):
            if marker: (P/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]');os.rmdir(P/self.A/'.own-tmp-bmad-a');(P/self.A/'.own-tmp-bmad-a').write_text('f')
            for flags in ((),('--dry-run',)):
                self.go(*flags,expect=3,changes={})
                for say in (f'nothing was changed. {5 if marker else 4} things to see to','core.symlinks','could not be recorded',f'{m.NOTICE} is not a regular file',
                            f"{self.A}/.own-tmp-bmad-a {'is not a folder' if marker else 'exists and no interrupted copy'}"): self.assertIn(say,self.output)
                self.assertEqual('abandoned by deleting' in self.output,marker)
    def test_the_notices_file_is_read_only_as_a_regular_file(self):
        P=self.linked();notices=self.base/'THIRD_PARTY_NOTICES.md';kept=self.base/'kept.md';os.rename(notices,kept)
        os.symlink(kept,notices);self.go(expect=3,changes={});self.assertIn('the licence notice cannot be read',self.output);os.remove(notices)
        os.mkfifo(notices);self.go(expect=3,changes={});self.assertIn('the licence notice cannot be read',self.output);os.remove(notices)   # and is not waited on
        kept.write_bytes(b'## BMAD Method and its modules\n\xff\n');os.rename(kept,notices);self.go(expect=3,changes={})
    def test_a_resume_with_only_the_notice_left_still_opens_the_record_first(self):
        P=self.linked();Q=self.clean()
        for name in ('bmad-a','bmad-b'): os.remove(P/self.A/name);self.real(self.A,name);os.remove(P/self.C/name);self.pair(name)
        for folder in m.SKILL_FOLDERS:
            for name in ('agentic-flow','executable-workflow'): os.remove(P/folder/name)
        os.remove(P/self.A/'deploy');self.link(self.A,'deploy','../../.claude/skills/deploy');(P/m.OWN_MARKER).write_text('["bmad-a","bmad-b"]')
        real=os.mkdir;had=sorted(os.listdir(m.ROOT/'backups'))
        def denied(path,*a,**kw):
            if str(path).startswith(str(m.ROOT/'backups')+os.sep): raise PermissionError(13,'Permission denied',str(path))
            return real(path,*a,**kw)
        with mock.patch.object(m.os,'mkdir',denied): self.go(expect=3,changes={})            # no record, so no run: the marker and no notice
        self.assertIn('could not be recorded',self.output);self.assertTrue((P/m.OWN_MARKER).is_file());self.assertFalse(os.path.lexists(P/m.NOTICE))
        self.assertEqual(sorted(os.listdir(m.ROOT/'backups')),had)
        self.go(expect=0,changes={m.NOTICE:(None,self.text(self.NOTICE)),m.OWN_MARKER:(self.text('["bmad-a","bmad-b"]'),None)})
        self.assertEqual(self.recorded(self.manifests()[-1],P),[('notice',m.NOTICE)])
    def test_both_launchers_make_a_real_copy_from_a_workflow_of_their_own(self):
        # A whole second installation in a temporary folder: its launchers, its workflow, its skills, its record folder.
        iso=self.base/'iso';(iso/'workflow').mkdir(parents=True)
        shutil.copytree(SOURCE.parent/'setup',iso/'setup',ignore=shutil.ignore_patterns('tests','__pycache__'))
        shutil.copytree(SOURCE.parent/'scripts',iso/'scripts',ignore=shutil.ignore_patterns('tests','__pycache__','node_modules'))
        for name in ('manage.py','test_tiers.py'): shutil.copy(SOURCE/name,iso/'workflow'/name)
        shutil.copytree(m.ROOT/'skills',iso/'workflow/skills');shutil.copy(self.base/'THIRD_PARTY_NOTICES.md',iso/'THIRD_PARTY_NOTICES.md')
        real_backups=_snapshot(SOURCE/'backups');m.ROOT=iso/'workflow'                          # fixtures and expectations now speak of that one
        for index,launch in enumerate(((str(iso/'workflow/manage.py'),),(str(iso/'setup/afp.py'),'workflow'),(str(iso/'setup/afp.py'),'workflow','--'))):
            P=self.base/f'launched{index}';P.mkdir();self.linked(P);(P/self.A/'.own-tmp-bmad-a').mkdir();(P/self.A/'.own-tmp-bmad-a/mine').write_text('m')
            sentinel=self.base/'elsewhere';sentinel.mkdir(exist_ok=True);(sentinel/'keep').write_text('k');outside=_snapshot(sentinel)
            def run(*flags):
                before=_snapshot(P);had=len(self.manifests())
                done=subprocess.run([sys.executable,*launch,'skills','own',*flags,str(P)],capture_output=True,text=True,timeout=120,env=self.child_env())
                after=_snapshot(P);self.assertEqual(outside,_snapshot(sentinel));self.assertNotIn('Traceback',done.stdout+done.stderr)
                return done,self.difference(before,after),after,self.manifests()[had:]
            done,diff,after,new=run()
            self.assertEqual((done.returncode,diff,new),(3,{},[]),done.stdout+done.stderr);self.assertIn('--set-aside-temporaries',done.stdout)
            done,diff,after,new=run('--set-aside-temporaries')
            changes=self.whole(P);changes[f'{self.A}/.own-tmp-bmad-a']=(('dir',0o755),None);changes[f'{self.A}/.own-tmp-bmad-a/mine']=(self.text('m'),None)
            self.assertEqual(done.returncode,0,done.stdout+done.stderr);self.assertEqual(diff,changes)
            self.assertEqual(len(new),1);self.assertEqual(self.recorded(new[0],P),self.claims(diff,after,[f'{self.A}/.own-tmp-bmad-a']))
            self.assertEqual((Path(new[0][0]['moved'])/'mine').read_text(),'m');self.assertTrue(new[0][0]['moved'].startswith(str(iso/'workflow/backups')))
        self.assertEqual(_snapshot(SOURCE/'backups'),real_backups)                                 # nothing of this reached the checkout's own record folder
    def test_temporaries_are_set_aside_only_when_asked(self):
        names=('bmad-a','bmad-b','bmad-c');self.skill(m.ROOT/'skills/bmad-c');P=self.linked(names=names);(self.base/'elsewhere').mkdir()
        (P/self.A/'.own-tmp-bmad-a/deep').mkdir(parents=True);(P/self.A/'.own-tmp-bmad-a/deep/mine').write_text('mine');os.symlink(self.base/'elsewhere',P/self.A/'.own-tmp-bmad-a/out')
        (P/self.A/'.own-tmp-bmad-b').write_text('a file');os.symlink(self.base/'elsewhere',P/self.A/'.own-tmp-bmad-c')
        (P/self.A/'.own-tmp-bmad-b').chmod(0o640);(P/self.A/'.own-tmp-bmad-a').chmod(0o750);full=_snapshot(P)
        was={rel[len(self.A)+1:]:value for rel,value in full.items() if rel.startswith(f'{self.A}/.own-tmp-')}
        self.assertEqual(was['.own-tmp-bmad-b'],self.text('a file',0o640));self.assertEqual(was['.own-tmp-bmad-a'],('dir',0o750))
        for flags in ((),('--dry-run',),('--drop-workflow-links',)):
            self.go(*flags,expect=3,changes={})
            for name in names: self.assertIn(f'{self.A}/.own-tmp-{name} exists and no interrupted copy is on record (--set-aside-temporaries',self.output)
        self.go('--dry-run','--set-aside-temporaries',expect=0,changes={});self.assertIn('set aside (3):',self.output)
        changes=self.whole(names=names);aside=[f'{self.A}/.own-tmp-{n}' for n in names]
        for rel in aside: changes[rel]=(full[rel],None)
        for rel in (k for k in full if k.startswith(f'{self.A}/.own-tmp-bmad-a/')): changes[rel]=(full[rel],None)
        self.go('--set-aside-temporaries',expect=0,changes=changes,aside=aside)
        kept=m.ROOT/'backups'/os.listdir(m.ROOT/'backups')[0]/'set-aside'
        self.assertEqual(_snapshot(kept),was)                                                    # each exactly as it was: kind, mode, bytes, link text
        moved=[c for c in self.manifests()[0] if 'moved' in c];self.assertEqual([c['moved'] for c in moved],[str(kept/f'.own-tmp-{n}') for n in names])
        self.assertEqual(self.manifests()[0][:3],moved)                                           # first, before anything else
    def test_a_temporary_that_cannot_be_set_aside_stops_the_run(self):
        P=self.linked();(P/self.A/'.own-tmp-bmad-a').mkdir();self.clean()
        patch=self.failing('rename','set-aside/.own-tmp-bmad-a',error=18)
        with mock.patch.object(m.os,'rename',patch['rename']): self.go('--set-aside-temporaries',expect=1,changes={})
        self.assertIn(f'A step failed (set aside {self.A}/.own-tmp-bmad-a:',self.output);self.assertFalse(os.path.lexists(P/m.OWN_MARKER))
        self.assertEqual(len(os.listdir(m.ROOT/'backups')),1)                                    # the other project's record; none for this run
        self.go('--set-aside-temporaries',expect=0,same_as=None,changes=dict(self.whole(),**{f'{self.A}/.own-tmp-bmad-a':(('dir',0o755),None)}),aside=[f'{self.A}/.own-tmp-bmad-a'])
    def test_working_files_left_behind_are_replaced_not_written_into(self):
        P=self.linked();outside=self.base/'outside-file';outside.write_text('precious')
        os.link(outside,P/m.OWN_NEW);os.link(outside,P/m.NOTICE_NEW)                              # hard links to a file outside the project
        changes=self.whole();changes[m.OWN_NEW]=(self.text('precious'),None);changes[m.NOTICE_NEW]=(self.text('precious'),None)
        self.go(expect=0,changes=changes);self.assertEqual(outside.read_text(),'precious')
    def test_an_existing_notice_is_left_as_it_is(self):
        P=self.linked();(P/m.NOTICE).write_text('the project wrote this\n')
        self.go('--dry-run',expect=0,changes={});self.assertNotIn('write the licence notice',self.output)
        changes=self.whole();del changes[m.NOTICE]
        self.go(expect=0,changes=changes);self.assertEqual((P/m.NOTICE).read_text(),'the project wrote this\n')
    def test_what_own_cannot_fix_still_gives_exit_1(self):
        P=self.linked();(self.base/'elsewhere').mkdir();self.link(self.C,'foreign',str(self.base/'elsewhere'))
        self.real(self.C,'mine');(P/self.A/'mine').write_text('in the way')
        self.go('--dry-run',expect=1,changes={});self.assertIn('would exit 1: obstruction, blocked',self.output)
        self.go(expect=1,changes=self.whole());self.assertIn('Left for you: obstruction, unpaired',self.output)
    # ---- with git ----
    def test_committed_result_works_in_a_worktree_and_a_clone_without_the_workflow(self):
        P=self.project;self.real(self.C,'deploy')
        with contextlib.redirect_stdout(io.StringIO()): m.init(P,m.Writer())                     # as a project really gets them
        for folder in m.SKILL_FOLDERS: self.assertTrue((P/folder/'bmad-a').is_symlink())
        self.git('init','-q');self.git('add','-A',':!.claude/skills',':!.agents/skills');self.git('add',f'{self.C}/deploy');self.git('commit','-q','-m','the project as it was')
        changes=self.whole();changes[f'{self.A}/deploy']=(('link','as found'),changes[f'{self.A}/deploy'][1])
        self.go(expect=0,changes=changes,links_as_found=True)
        self.git('add',self.C,self.A,'_bmad');self.git('commit','-q','-m','own the skills')
        self.check(expect=[])
        inventory=sorted([f'{self.A}/{n}/{rel}' for n in ('bmad-a','bmad-b') for rel in self.FILES]+[m.NOTICE,f'{self.A}/deploy'])
        self.assertEqual(sorted(self.git('ls-files',self.A).stdout.splitlines()),inventory)
        tree=self.base/'tree';clone=self.base/'clone'
        self.git('worktree','add','-q',str(tree),'-b','side');self.git('clone','-q',str(P),str(clone),cwd=self.base)
        sums={(n,rel):self.sha(m.ROOT/'skills'/n/rel) for n in ('bmad-a','bmad-b') for rel in self.FILES}
        second=self.base/'wf-second';os.rename(m.ROOT,second);m.ROOT=second                       # the first workflow folder is gone
        for where,admin in ((tree,[P/'.git']),(clone,[clone/'.git'])):
            for (name,rel),digest in sums.items():
                self.assertEqual(self.sha(where/self.A/name/rel),digest);self.assertEqual(self.sha(where/self.C/name/rel),digest)
                self.assertEqual(os.access(where/self.A/name/rel,os.X_OK),self.FILES[rel]==0o755,(name,rel))
            self.assertTrue((where/self.A/'deploy/SKILL.md').is_file());self.assertEqual((where/m.NOTICE).read_text(),self.NOTICE)
            for line in (l for l in self.git('ls-files','-s',cwd=where).stdout.splitlines() if l.startswith('120000')):
                self.assertFalse(os.readlink(where/line.split('\t')[1]).startswith('/'),line)
            self.check(where,admin=admin,expect=[])
    def test_ignored_files_surface_in_the_check(self):
        P=self.linked();self.git('init','-q');(P/'.gitignore').write_text('resources/\n')
        self.go(expect=0,changes=self.whole())
        self.git('add',self.C,self.A,'_bmad','.gitignore');self.git('commit','-q','-m','c')
        report=m.skills_report(P);self.assertIn('ignored',report['reasons'])
        self.assertEqual(sorted(report['git']['ignored']),sorted(f'{f}/{n}/resources/r1.md' for f,n in ((self.A,'bmad-a'),(self.A,'bmad-b'),(self.C,'deploy'))))
        out=io.StringIO()
        with contextlib.redirect_stdout(out): self.assertEqual(m.skills_check(P),1)
    def test_the_shipped_set(self):
        shutil.rmtree(m.ROOT/'skills');shutil.copytree(SOURCE/'skills',m.ROOT/'skills',symlinks=True)
        shutil.copy(SOURCE.parent/'THIRD_PARTY_NOTICES.md',self.base/'THIRD_PARTY_NOTICES.md')
        P=self.base/'fresh';P.mkdir()
        shipped=sorted(n for n in os.listdir(SOURCE/'skills') if n.startswith('bmad-'))
        section=(SOURCE.parent/'THIRD_PARTY_NOTICES.md').read_text().split('\n## BMAD Method and its modules',1)[1].split('\n## ',1)[0]
        changes={rel:(None,('dir',0o755)) for rel in ('.agents','.agents/skills','.claude','.claude/skills')}
        for name in shipped:
            changes.update(self.source_tree(SOURCE/'skills'/name,f'{self.A}/{name}'));changes[f'{self.C}/{name}']=(None,('link',f'../../.agents/skills/{name}'))
        changes[m.NOTICE]=(None,self.text('## BMAD Method and its modules'+section.rstrip('\n')+'\n'))
        self.go(project=P,expect=0,changes=changes)
        self.assertGreaterEqual(len(shipped),77);self.assertEqual(sorted(n for n in os.listdir(P/self.A) if not n.startswith('BMAD-')),shipped)
        def files(top): return sorted(str(Path(d,f).relative_to(top)) for d,_,fs in os.walk(top) if '__pycache__' not in Path(d).parts for f in fs if not (f.endswith('.pyc') or f=='.DS_Store'))
        for name in shipped: self.assertEqual(files(P/self.A/name),files(SOURCE/'skills'/name),name)
        self.assertEqual(sum(c['folder'] for c in self.manifests()[0] if 'folder' in c),sum(len(files(SOURCE/'skills'/n)) for n in shipped))
        for name in ('agentic-flow','executable-workflow'): self.assertFalse(os.path.lexists(P/self.A/name))
        lines=(SOURCE.parent/'THIRD_PARTY_NOTICES.md').read_text().splitlines(keepends=True)
        start=next(i for i,l in enumerate(lines) if l.startswith('## BMAD Method and its modules'));end=next(i for i in range(start+1,len(lines)) if lines[i].startswith('## '))
        self.assertEqual((P/m.NOTICE).read_text(),''.join(lines[start:end]).rstrip('\n')+'\n');self.assertIn('Permission is hereby granted',(P/m.NOTICE).read_text())
        self.assertEqual(m.skills_report(P,git=False)['reasons'],[])
    def test_documents_describe_the_copy(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            for word in ('--set-aside-temporaries','BMAD-NOTICE.md','THIRD_PARTY_NOTICES.md','all or nothing','.own-in-progress'): self.assertIn(word,text)
            self.assertNotIn('it copies nothing',text)
        self.assertIn('\n147. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())
        usage=subprocess.run([sys.executable,str(SOURCE.parent/'setup/afp.py'),'workflow'],capture_output=True,text=True,env=self.child_env()).stdout
        self.assertIn('--set-aside-temporaries',usage)


# ---- Story 0c: the machine-wide BMAD links are retired, and restored, only by `skills machine` ----
class SkillsMachine(SkillsCase):
    C='.claude/skills';A='.agents/skills'
    difference=SkillsOwn.difference
    def setUp(self):
        super().setUp()
        (m.ROOT/'imported-skills/frontend-design').mkdir(parents=True);(m.ROOT/'imported-skills/frontend-design/SKILL.md').write_text('x')
        for name in ('session_hook.py',): (m.ROOT/name).write_text('# hook\n')
        with contextlib.redirect_stdout(io.StringIO()): m.globals_setup(m.Writer())      # the machine as set-up leaves it
        self.share=m.HOME/'.local/share/agentic-flow'
        self.state=m.HOME/'.local/state/agentic-flow/machine-skills.json'
        self.made=_snapshot(m.HOME)
    def config(self,projects):
        path=self.base/'xdg/agentic-flow/config.json';path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({'projects':projects}) if not isinstance(projects,str) else projects);return path
    def ready(self,name):
        P=self.base/name;P.mkdir();self.healthy(P);return P
    def unready(self,name):
        P=self.base/name;P.mkdir();self.real(self.C,'bmad-a',P);return P                # real, but unpaired and not committed
    def links(self,names=('bmad-a','bmad-b')):
        return {f'{f}/{n}':(('link',str(self.share/'skills'/n)),None) for f in (self.C,self.A) for n in names}
    RETIRED='{"bmad": "retired"}\n'
    def retired(self): return {'.local/state/agentic-flow/machine-skills.json':(None,('file',0o644,hashlib.sha256(self.RETIRED.encode()).hexdigest()))}
    def manifests(self):
        store=m.ROOT/'backups'
        return [json.loads((store/n/'manifest.json').read_text()) for n in sorted(os.listdir(store))] if store.is_dir() and not store.is_symlink() else []
    def claims(self,diff):
        out=[]
        for rel,(was,now) in diff.items():
            if rel.endswith('machine-skills.json'): out.append(('state','retired' if now else 'removed'))
            elif was and was[0]=='link' and now is None: out.append(('removed',rel,was[1]))
            elif was is None and now and now[0]=='link': out.append(('created',rel,now[1]))
            else: out.append(('other',rel,was,now))
        return sorted(out)
    def recorded(self,changes):
        out=[]
        for c in changes:
            rel=os.path.relpath(c['path'],m.HOME)
            if 'state' in c: out.append(('state',c['state']))
            elif c.get('removed'): out.append(('removed',rel,c['symlink']))
            else: out.append(('created',rel,c['link']))
        return sorted(out)
    def go(self,*argv,expect=None,changes=None,record=True,others=()):
        # Runs the command with the whole home folder, the given projects, a sentinel outside and the record folder
        # compared before and after. `changes` is the whole difference expected in the home folder.
        sentinel=self.base/'elsewhere';sentinel.mkdir(exist_ok=True);(sentinel/'keep').write_text('k')
        before=_snapshot(m.HOME);rest=[_snapshot(p) for p in (sentinel,*others)];had=len(self.manifests());store=_snapshot(m.ROOT/'backups')
        out=io.StringIO();err=io.StringIO();code=None
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err),mock.patch.object(sys,'argv',['manage.py','skills','machine',*argv]):
            try: code=m.main()
            except SystemExit as stop: code=stop.code
        self.output=out.getvalue()+err.getvalue();self.diff=self.difference(before,_snapshot(m.HOME))
        self.assertEqual(self.diff,changes or {},self.output);self.assertEqual(rest,[_snapshot(p) for p in (sentinel,*others)],self.output)
        new=self.manifests()[had:];self.assertLessEqual(len(new),1)
        if not self.diff: self.assertEqual((new,self.difference(store,_snapshot(m.ROOT/'backups'))),([],{}),self.output)
        if record: self.assertEqual(self.recorded([c for one in new for c in one]),self.claims(self.diff),self.output)
        if expect is not None: self.assertEqual(code,expect,self.output)
        return code

    def test_set_up_links_every_skill_and_check_lists_the_bmad_ones(self):
        for folder,extra in ((self.C,[]),(self.A,['frontend-design'])):
            self.assertEqual(sorted(os.listdir(m.HOME/folder)),sorted(['agentic-flow','bmad-a','bmad-b','executable-workflow',*extra]))
        self.go('check',expect=0)
        for say in (f'{m.HOME}/{self.C}: 2 machine link(s)',f"    bmad-a -> {self.share}/skills/bmad-a",'Machine state: not retired','Projects: none recorded, none given'): self.assertIn(say,self.output)
        self.assertNotIn('agentic-flow ->',self.output);self.assertNotIn('frontend-design',self.output)
    def test_the_configuration_path_is_afps(self):
        spec=importlib.util.spec_from_file_location('afp_lib_for_test',SOURCE.parent/'scripts/afp_lib.py');af=importlib.util.module_from_spec(spec);spec.loader.exec_module(af)
        for env in ({'AGENTIC_FLOW_CONFIG':'~/x/c.json'},{'XDG_CONFIG_HOME':str(self.base/'xdg2')},{}):
            with mock.patch.dict(os.environ,env):
                for name in ('AGENTIC_FLOW_CONFIG','XDG_CONFIG_HOME'):
                    if name not in env: os.environ.pop(name,None)
                with mock.patch.object(af,'HOME',m.HOME),mock.patch.object(af,'SYSTEM','Linux'): self.assertEqual(m.afp_config_path(),af.config_path(),env)
    def test_every_recorded_project_is_checked_however_the_command_is_given(self):
        good=self.ready('good');bad=self.unready('bad');extra=self.ready('extra')
        self.config({'good':{'repo':str(good)},'bad':{'repo':str(bad)},'norepo':{'space_id':'1'},'gone':{'repo':str(self.base/'gone')}})
        self.go('check',expect=1,others=(good,bad))
        for say in (f'Project good ({good}): ready','Project bad','not ready: unpaired','Project norepo (no path): not ready: recorded without a repository path',
                    'Project gone','its folder is missing','result: not ready to retire'): self.assertIn(say,self.output)
        for argv in (['retire'],['retire','--project',str(good)],['retire','--project',str(extra)],['retire','--dry-run'],['retire','--except','bad'],
                     ['retire','--except','bad','--except','norepo']):
            self.go(*argv,expect=3,others=(good,bad));self.assertIn('nothing was changed',self.output);self.assertIn('gone is not ready (its folder is missing)',self.output)
        self.assertIn('--except',self.output)
        self.go('retire','--except','bad','--except','norepo','--except','gone','--except','nobody',expect=3);self.assertIn('--except nobody matches no project considered',self.output)
        self.go('retire','--except',str(bad),'--except','norepo','--except',str(self.base/'gone'),'--project',str(extra),expect=0,
                changes=dict(self.links(),**self.retired()),others=(good,bad,extra))                       # by path and by name
        for say in ('Excepted: bad will have no machine-provided BMAD skills','Excepted: norepo','Excepted: gone',f'Project {extra} (not recorded): ready'): self.assertIn(say,self.output)
    def test_a_refused_project_is_not_ready(self):
        P=self.ready('linked');os.rename(P/'.claude',P/'real');os.symlink('real',P/'.claude');self.config({'linked':{'repo':str(P)},'home':{'repo':str(m.HOME)}})
        self.go('check',expect=1);self.assertIn('Project linked',self.output);self.assertIn('.claude is a symlink',self.output)
        self.go('retire',expect=3);self.assertIn('linked is not ready',self.output);self.assertIn('home is not ready',self.output)
    def test_an_unreadable_configuration_never_lets_it_through(self):
        for content in ('{','[]','{"projects": []}','{"projects": {"a": "b"}}'):
            self.config(content);self.go('check',expect=1);self.assertIn('Recorded projects:',self.output)
            self.go('retire',expect=3);self.go('retire','--dry-run',expect=3);self.assertIn('config.json',self.output)
        self.config('{"other": 1}');self.go('retire',expect=0,changes=dict(self.links(),**self.retired()))   # a file with no projects: none recorded
    def test_only_the_installers_links_go(self):
        mine=self.base/'mine';self.skill(mine/'bmad-mine')
        os.symlink(mine/'bmad-mine',m.HOME/self.C/'bmad-mine')                                    # someone's own link
        self.skill(m.HOME/self.A/'bmad-real')                                                     # a real folder
        os.symlink(str(m.ROOT/'skills/../../mine/bmad-mine'),m.HOME/self.C/'bmad-escape')         # looks like the workflow's, leads out of it
        (m.HOME/self.C/'bmad-file').write_text('f')
        os.symlink(str(m.HOME/'.local/share/executable-workflow/skills/bmad-a'),m.HOME/self.A/'bmad-old-name')   # through the earlier install name
        os.symlink(str(self.share/'skills/bmad-b'),m.HOME/self.C/'bmad-b.new')                    # a leftover of an interrupted repoint
        os.symlink(str(m.ROOT/'skills/bmad-gone'),m.HOME/self.A/'bmad-gone')                      # dangling, into this checkout
        changes=dict(self.links(),**self.retired())
        changes[f'{self.A}/bmad-old-name']=(('link',str(m.HOME/'.local/share/executable-workflow/skills/bmad-a')),None)
        changes[f'{self.C}/bmad-b.new']=(('link',str(self.share/'skills/bmad-b')),None);changes[f'{self.A}/bmad-gone']=(('link',str(m.ROOT/'skills/bmad-gone')),None)
        self.go('retire','--dry-run',expect=0)
        for name in ('bmad-mine','bmad-escape','bmad-file','bmad-real'): self.assertIn(f"    {name} (not the installer's, left alone)",self.output)
        self.go('retire',expect=0,changes=changes,others=(mine,))
        self.assertEqual(sorted(os.listdir(m.HOME/self.C)),['agentic-flow','bmad-escape','bmad-file','bmad-mine','executable-workflow'])
        self.assertEqual(sorted(os.listdir(m.HOME/self.A)),['agentic-flow','bmad-real','executable-workflow','frontend-design'])
    def test_retire_twice_dry_run_and_many_links(self):
        names=[f'bmad-n{i:02d}' for i in range(12)]
        for name in names: self.skill(m.ROOT/'skills'/name)
        with contextlib.redirect_stdout(io.StringIO()): m.globals_setup(m.Writer())
        every=('bmad-a','bmad-b',*names)
        self.go('retire','--dry-run',expect=0);plan=self.output
        self.assertIn('Plan: remove 28 machine link(s); mark this machine retired',plan);self.assertIn('dry run: nothing was written',plan)
        for name in names: self.assertIn(f"    {m.HOME}/{self.A}/{name} (was {self.share}/skills/{name})\n",plan)
        self.go('retire',expect=0,changes=dict(self.links(every),**self.retired()))
        self.assertEqual(self.manifests()[0][-1],{'path':str(self.state),'existed':False,'state':'retired'})
        self.go('retire',expect=0);self.assertIn('nothing to change',self.output);self.go('check',expect=0);self.assertIn('Machine state: retired',self.output)
        os.symlink(str(self.share/'skills/bmad-a'),m.HOME/self.C/'bmad-a')                        # one came back by other means
        self.go('check',expect=0);self.assertIn('1 machine link(s)',self.output);self.assertIn('Machine state: retired',self.output)
        self.go('retire',expect=0,changes={f'{self.C}/bmad-a':(('link',str(self.share/'skills/bmad-a')),None)})
    def test_flags_in_full_and_unknown_actions(self):
        for argv in (['retire','--dry'],['retire','--exc','x'],['check','--proj','x'],['remove'],['restore','--project','x']):
            self.go(*argv,expect=2)
    def test_what_makes_the_machine_unusable_is_refused_and_named_together(self):
        os.rename(m.HOME/'.claude',m.HOME/'claude-real');os.symlink('claude-real',m.HOME/'.claude')
        (m.ROOT/'backups').write_text('x');self.state.write_text('{"bmad": "something else"}')
        for action in ('retire','restore'):
            self.go(action,expect=3)
            for say in ('3 thing(s) to see to',f"{m.HOME/'.claude'} is a symlink or not a folder",'is not this command\'s file','so the changes could not be recorded there'): self.assertIn(say,self.output)
        self.go('check',expect=1);self.assertIn('unusable:',self.output);self.assertIn("is not this command's file",self.output)
        os.remove(m.ROOT/'backups');os.remove(self.state);os.remove(m.HOME/'.claude');os.rename(m.HOME/'claude-real',m.HOME/'.claude')
        os.rename(m.HOME/'.local/state/agentic-flow',m.HOME/'.local/state/kept');os.symlink('kept',m.HOME/'.local/state/agentic-flow')   # the state folder, redirected
        self.go('retire',expect=3);self.assertIn('so the state could not be kept there',self.output)
        os.remove(m.HOME/'.local/state/agentic-flow');os.rename(m.HOME/'.local/state/kept',m.HOME/'.local/state/agentic-flow')
        real=os.mkdir
        def denied(path,*a,**kw):
            if str(path).startswith(str(m.ROOT/'backups')): raise PermissionError(13,'Permission denied',str(path))
            return real(path,*a,**kw)
        with mock.patch.object(m.os,'mkdir',denied): self.go('retire',expect=3)
        self.assertIn('could not be recorded',self.output)
    def test_anything_else_at_the_state_files_path_is_not_taken_for_a_state(self):
        for make in (lambda:self.state.mkdir(),lambda:os.symlink(self.base/'gitconfig',self.state),lambda:self.state.write_text('{')):
            make();self.go('retire',expect=3);self.assertIn("is not this command's file",self.output)
            self.go('restore',expect=3);self.go('check',expect=1)
            with contextlib.redirect_stdout(io.StringIO()): m.globals_setup(m.Writer())            # and set-up goes on linking: not retired
            self.assertTrue((m.HOME/self.C/'bmad-a').is_symlink())
            os.rmdir(self.state) if self.state.is_dir() and not self.state.is_symlink() else os.remove(self.state)
    def test_a_file_that_is_not_ours_where_the_state_is_written_is_kept(self):
        fresh=self.state.with_name('machine-skills.json.new')
        for make in (lambda:fresh.write_text('someone else wrote this\n'),lambda:os.symlink(self.base/'gitconfig',fresh),lambda:fresh.mkdir()):
            make();self.go('retire',expect=3);self.go('retire','--dry-run',expect=3);self.assertIn(f"{fresh} is not this command's file",self.output)
            os.rmdir(fresh) if fresh.is_dir() and not fresh.is_symlink() else os.remove(fresh)
    def test_a_missing_machine_folder_counts_as_empty(self):
        shutil.rmtree(m.HOME/'.agents')
        self.go('check',expect=0);self.assertIn(f'{m.HOME}/{self.A}: 0 machine link(s)',self.output)
        changes={k:v for k,v in dict(self.links(),**self.retired()).items() if not k.startswith(self.A)}
        self.go('retire',expect=0,changes=changes)
    def test_a_failed_removal_and_a_failed_state_write_are_finished_by_a_second_run(self):
        real=os.unlink
        def unlink(path,*a,**kw):
            if str(path).endswith(f'{self.A}/bmad-a'): raise PermissionError(13,'Permission denied',str(path))
            return real(path,*a,**kw)
        first={k:v for k,v in self.links().items() if k.startswith(self.C)}
        with mock.patch.object(m.os,'unlink',unlink): self.go('retire',expect=1,changes=first)
        self.assertIn(f'A step failed (remove {m.HOME}/{self.A}/bmad-a: Permission denied)',self.output);self.assertEqual(m.machine_state(),'none')
        real_rename=os.rename
        def rename(a,b,**kw):
            if str(b).endswith('machine-skills.json'): raise OSError(28,'No space left on device',str(b))
            return real_rename(a,b,**kw)
        second={k:v for k,v in self.links().items() if k.startswith(self.A)}
        second['.local/state/agentic-flow/machine-skills.json.new']=(None,('file',0o644,hashlib.sha256(self.RETIRED.encode()).hexdigest()))
        with mock.patch.object(m.os,'rename',rename): self.go('retire',expect=1,changes=second,record=False)
        self.assertIn('A step failed (write',self.output);self.assertEqual(self.recorded(self.manifests()[-1]),sorted(('removed',k,v[0][1]) for k,v in second.items() if k.startswith(self.A)))
        third=self.retired();third['.local/state/agentic-flow/machine-skills.json.new']=(second['.local/state/agentic-flow/machine-skills.json.new'][1],None)
        self.go('retire',expect=0,changes=third,record=False);self.assertEqual(m.machine_state(),'retired')
        self.assertEqual(self.recorded(self.manifests()[-1]),[('state','retired')])
    def test_the_record_is_printed_if_it_cannot_be_kept(self):
        real_open,real_write=os.open,os.write;seen={'n':0}
        def opened(path,*a,**kw):
            handle=real_open(path,*a,**kw)
            if str(path).endswith('manifest.json'): seen['record']=handle
            return handle
        def write(handle,data):
            if handle==seen.get('record'):
                seen['n']+=1
                if seen['n']>1: raise OSError(28,'No space left on device')
            return real_write(handle,data)
        first={f'{self.C}/bmad-a':self.links()[f'{self.C}/bmad-a']}
        with mock.patch.object(m.os,'open',opened),mock.patch.object(m.os,'write',write): self.go('retire',expect=1,changes=first,record=False)
        printed=json.loads(self.output.split('The changes made were:\n')[1].split('\n  A step failed')[0])
        self.assertEqual(self.recorded(printed),self.claims(first))
    def test_once_retired_set_up_makes_no_bmad_link_and_changes_nothing_else(self):
        self.go('retire',expect=0,changes=dict(self.links(),**self.retired()))
        old=str(self.base/'former/skills/bmad-b');os.symlink(old,m.HOME/self.C/'bmad-b')         # came back, with a target of another day
        (m.ROOT/'skills/bmad-new').mkdir();(m.ROOT/'skills/bmad-new/SKILL.md').write_text('n');self.skill(m.ROOT/'skills/tool-new')
        with contextlib.redirect_stdout(io.StringIO()): m.globals_setup(m.Writer())
        after=_snapshot(m.HOME);diff=self.difference(self.made,after)
        expected=dict(self.links(),**self.retired());expected[f'{self.C}/bmad-b']=(expected[f'{self.C}/bmad-b'][0],('link',old))
        for folder in (self.C,self.A): expected[f'{folder}/tool-new']=(None,('link',str(self.share/'skills/tool-new')))    # a skill that is not BMAD's is still linked
        self.assertEqual(diff,expected)                                                             # hooks, settings, commands, instructions: all as before
        self.assertEqual(sorted(os.listdir(m.HOME/self.A)),['agentic-flow','executable-workflow','frontend-design','tool-new'])
        os.remove(self.state)                                                                       # not retired: every skill again, as ever
        with contextlib.redirect_stdout(io.StringIO()): m.globals_setup(m.Writer())
        self.assertEqual(sorted(os.listdir(m.HOME/self.A)),['agentic-flow','bmad-a','bmad-b','bmad-new','executable-workflow','frontend-design','tool-new'])
    def test_restore_puts_the_machine_back_as_set_up_left_it(self):
        self.go('retire',expect=0,changes=dict(self.links(),**self.retired()))
        back={k:(None,v[0]) for k,v in self.links().items()};back.update({k:(v[1],None) for k,v in self.retired().items()})
        self.go('restore',expect=0,changes=back);self.assertEqual(_snapshot(m.HOME),self.made)
        self.assertEqual(self.manifests()[-1][-1],{'path':str(self.state),'existed':True,'state':'removed'})
        self.go('restore',expect=0);self.assertIn('nothing to change',self.output)                 # not retired, nothing missing
        for folder in (self.C,self.A):
            for name in ('bmad-a','bmad-b'): self.assertIn(f'    {m.HOME}/{folder}/{name} is already in place\n',self.output)   # every occupied path is named
        os.remove(m.HOME/self.C/'bmad-a');os.remove(m.HOME/self.A/'bmad-b');(m.HOME/self.A/'bmad-b').write_text('mine')
        self.go('restore',expect=0,changes={f'{self.C}/bmad-a':(None,('link',str(self.share/'skills/bmad-a')))})   # not retired: only what is missing
        self.assertIn(f'    {m.HOME}/{self.A}/bmad-b is taken and left as it is\n',self.output);self.assertIn(f'    {m.HOME}/{self.A}/bmad-a is already in place\n',self.output)
    def test_restore_needs_set_up_from_this_checkout(self):
        self.go('retire',expect=0,changes=dict(self.links(),**self.retired()))
        other=self.base/'other-checkout';other.mkdir();os.remove(self.share);os.symlink(other,self.share)
        self.go('restore',expect=3);self.assertIn('does not lead to this checkout: run globals first',self.output)
        os.remove(self.share);self.go('restore',expect=3);self.assertIn('is missing: run globals first',self.output)
        self.share.mkdir()                                                                          # a real folder holds the install path
        back={k:(None,('link',str(m.ROOT/'skills'/Path(k).name))) for k in self.links()};back.update({k:(v[1],None) for k,v in self.retired().items()})
        self.go('restore',expect=0,changes=back)
    def test_a_failed_restore_is_finished_by_a_second_run(self):
        self.go('retire',expect=0,changes=dict(self.links(),**self.retired()));real=os.symlink
        def symlink(text,path,**kw):
            if str(path).endswith(f'{self.A}/bmad-a'): raise OSError(28,'No space left on device',str(text),None,str(path))
            return real(text,path,**kw)
        first={k:(None,v[0]) for k,v in self.links().items() if k.startswith(self.C)}
        with mock.patch.object(m.os,'symlink',symlink): self.go('restore',expect=1,changes=first)
        self.assertEqual(m.machine_state(),'retired')
        rest={k:(None,v[0]) for k,v in self.links().items() if k.startswith(self.A)};rest.update({k:(v[1],None) for k,v in self.retired().items()})
        self.go('restore',expect=0,changes=rest);self.assertEqual(_snapshot(m.HOME),self.made)
    def test_differences_from_the_workflows_copies_are_listed_in_full(self):
        names=[f'bmad-n{i:02d}' for i in range(12)]
        for name in names: self.skill(m.ROOT/'skills'/name)
        P=self.base/'proj';P.mkdir();self.healthy(P,names=('bmad-a','bmad-b','bmad-own',*names),repo=False)
        (P/self.A/'bmad-a/SKILL.md').write_text('changed\n');(P/self.A/'bmad-b/scripts/run.sh').chmod(0o644)
        for name in names[:11]: (P/self.A/name/'extra.md').write_text('e')
        self.skill(m.ROOT/'skills/bmad-shipped');self.git('init','-q',cwd=P);self.commit(P);self.config({'proj':{'repo':str(P)}})
        self.go('check',expect=0,others=(P,))
        self.assertIn('    differs (13):',self.output);self.assertIn('    only in the project (1):\n      bmad-own',self.output);self.assertIn('    only in the workflow (1):\n      bmad-shipped',self.output)
        for name in ('bmad-a','bmad-b',*names[:11]): self.assertIn(f'      {name}\n',self.output)
        self.assertNotIn(f'      {names[11]}\n',self.output)
    def test_nothing_but_this_command_retires_or_restores(self):
        source=(SOURCE.parent/'setup/afp.py').read_text()
        lines=[line for line in source.splitlines() if 'skills machine' in line or "'machine'" in line or '"machine"' in line]
        self.assertTrue(lines);self.assertTrue(all(line.strip().startswith('say(') for line in lines),lines)   # afp names it only in its usage text
        self.go('retire',expect=0,changes=dict(self.links(),**self.retired()))
        with contextlib.redirect_stdout(io.StringIO()):                                             # what `afp update` and `afp install` run
            with mock.patch.object(sys,'argv',['manage.py','globals']): m.main()
        self.assertEqual([n for f in (self.C,self.A) for n in os.listdir(m.HOME/f) if n.startswith('bmad-')],[]);self.assertEqual(m.machine_state(),'retired')
    def test_both_launchers_from_an_installation_of_their_own(self):
        iso=self.base/'iso';(iso/'workflow').mkdir(parents=True)
        shutil.copytree(SOURCE.parent/'setup',iso/'setup',ignore=shutil.ignore_patterns('tests','__pycache__'))
        shutil.copytree(SOURCE.parent/'scripts',iso/'scripts',ignore=shutil.ignore_patterns('tests','__pycache__','node_modules'))
        for name in ('manage.py','test_tiers.py'): shutil.copy(SOURCE/name,iso/'workflow'/name)
        shutil.copytree(m.ROOT/'skills',iso/'workflow/skills');real_backups=_snapshot(SOURCE/'backups')
        good=self.ready('good');bad=self.unready('bad');self.config({'good':{'repo':str(good)},'bad':{'repo':str(bad)}})
        env=dict(self.child_env());env.pop('AGENTIC_FLOW_CONFIG',None)
        os.remove(self.share);os.symlink(iso/'workflow',self.share)                               # this machine was set up from that installation
        expected=dict(self.links(),**self.retired())
        for launch in ((str(iso/'workflow/manage.py'),),(str(iso/'setup/afp.py'),'workflow'),(str(iso/'setup/afp.py'),'workflow','--')):
            def run(*argv):
                before=_snapshot(m.HOME)
                done=subprocess.run([sys.executable,*launch,'skills','machine',*argv],capture_output=True,text=True,timeout=120,env=env)
                self.assertNotIn('Traceback',done.stdout+done.stderr);return done,self.difference(before,_snapshot(m.HOME))
            done,diff=run('check');self.assertEqual((done.returncode,diff),(1,{}),done.stdout+done.stderr);self.assertIn('Project bad',done.stdout)
            done,diff=run('retire','--project',str(good));self.assertEqual((done.returncode,diff),(3,{}),done.stdout+done.stderr);self.assertIn('bad is not ready',done.stdout)
            done,diff=run('retire','--except','bad');self.assertEqual(done.returncode,0,done.stdout+done.stderr);self.assertEqual(diff,expected)
            done,diff=run('restore');self.assertEqual(done.returncode,0,done.stdout+done.stderr)
            self.assertEqual(diff,{k:(v[1],v[0]) for k,v in expected.items()})
        self.assertEqual(_snapshot(SOURCE/'backups'),real_backups);self.assertEqual(len(os.listdir(iso/'workflow/backups')),6)
    def test_documents_describe_the_command(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            for word in ('skills machine check','skills machine retire','skills machine restore','--except','every recorded project'): self.assertIn(word,text)
        self.assertIn('\n148. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())
        usage=subprocess.run([sys.executable,str(SOURCE.parent/'setup/afp.py'),'workflow'],capture_output=True,text=True,env=self.child_env()).stdout
        self.assertIn('skills machine check|retire|restore',usage)


# ---- Story A1: a BMAD 7 project is recognised and left whole; BMAD 6 behaves as it did ----
class Bmad7Recognise(SkillsCase):
    C='.claude/skills';A='.agents/skills'
    FIXTURE=SOURCE/'tests/fixtures/bmad6-init-frozen.json'
    LOCK7='{"skills": {"bmad": {"source": "bmad-code-org/BMAD-METHOD"}}}'
    difference=SkillsOwn.difference
    def frozen(self,P):
        # The project as the fixture holds it: every path, with this run's folders replaced by placeholders before hashing.
        swaps=sorted(((str(P),'<PROJECT>'),(str(m.ROOT),'<ROOT>'),(str(m.HOME),'<HOME>')),key=lambda s:-len(s[0]));out={}
        def plain(data):
            for was,now in swaps: data=data.replace(was.encode(),now.encode())
            return data
        for folder,dirs,files in os.walk(P):
            for name in sorted(dirs+files):
                path=Path(folder)/name;rel=str(path.relative_to(P))
                if path.is_symlink(): out[rel]=['link',plain(os.readlink(path).encode()).decode()]
                elif path.is_dir(): out[rel]=['dir']
                else: out[rel]=['file',stat.S_IMODE(path.stat().st_mode),hashlib.sha256(plain(path.read_bytes())).hexdigest()]
            dirs[:]=[d for d in dirs if not (Path(folder)/d).is_symlink()]
        return out
    def start(self,state,name=None):
        P=self.base/(name or f'six-{state}');P.mkdir()
        if state=='existing':
            (P/'AGENTS.md').write_text('# Mine\n\nKeep this.\n');(P/'CLAUDE.md').write_text('@AGENTS.md\n')
            (P/'.claude').mkdir();(P/'.claude/settings.json').write_text('{"hooks": {"Stop": []}, "other": 1}\n')
            (P/'.codex').mkdir();(P/'.codex/hooks.json').write_text('{"hooks": {}}\n')
        elif state=='legacy':
            (P/'_bmad/bmm').mkdir(parents=True);(P/'_bmad/bmm/config.yaml').write_text('user_name: Pat\ncommunication_language: English\noutput_folder: docs\n')
        elif state=='align':
            (P/'.bmad-align').mkdir();(P/'.bmad-align/qa-runner.cjs').write_text('// old\n');(P/'.executable-workflow.json').write_text('{}\n')
        elif state=='owning': self.real(self.C,'bmad-a',P);self.real(self.C,'deploy',P)
        elif state=='leftover':
            self.link(self.C,'bmad-a',str(m.ROOT/'skills/bmad-a'),P)
            for folder in (self.C,self.A): self.link(folder,'bmad-b',str(m.ROOT/'skills/bmad-b'),P)
            self.real(self.C,'deploy',P)
        elif state=='lock-other': (P/'skills-lock.json').write_text('{"skills": {"bmad": {"source": "someone/else"}, "x": {"source": "bmad-code-org/BMAD-METHOD"}}}\n')
        elif state=='custom':
            (P/'_bmad/custom').mkdir(parents=True)
            (P/'_bmad/custom/bmad-build-auto.toml').write_text('# team\n[workflow]\nreview = "none"\nactivation_steps_append = ["say hello"]\n\n[[workflow.review_layers]]\nid = "team-lens"\ninstruction = "look twice"\n')
            (P/'_bmad/custom/bmad-build-auto.user.toml').write_text('[workflow]\nreview = "none"\n\n[[workflow.review_layers]]\nid = "executable-codex-qa"\ninstruction = ""\nwhen = "never"\n')
            (P/'_bmad/custom/bmad-code-review.toml').write_text('[agent]\nicon = "x"\n')
        elif state=='custom-review':                             # the other skill's personal layer, and none for build-auto
            (P/'_bmad/custom').mkdir(parents=True)
            (P/'_bmad/custom/bmad-code-review.toml').write_text('[workflow]\nreview = "none"\nother = 3\n\n[[workflow.review_layers]]\nid = "blind-hunter"\ninstruction = "team keeps this one"\n')
            (P/'_bmad/custom/bmad-code-review.user.toml').write_text('# mine\n[workflow]\nreview = "none"\nnote = "x"\n')
        return P
    STATES=('empty','existing','legacy','align','owning','leftover','lock-other','custom','custom-review')
    def init(self,P):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): w=m.Writer();m.init(P,w);w.finish()
        return out.getvalue(),w
    def test_bmad_6_projects_are_left_exactly_as_before(self):
        # The fixture was made by this test's own code run against the base revision's manage.py (main at a2ad465):
        #   BMAD6_FROZEN_WRITE=1 python3 -m unittest tests.test_manage.Bmad7Recognise.test_bmad_6_projects_are_left_exactly_as_before
        # with workflow/manage.py checked out from that revision. It holds hashes and placeholders, no machine's paths.
        got={}
        for state in self.STATES:
            P=self.start(state);self.init(P);got[state]=self.frozen(P)
        for state in ('custom','custom-review','empty'):                 # customize() called by itself, for each skill
            for skill in ('bmad-build-auto','bmad-code-review'):
                P=self.start(state,f'only-{state}-{skill}')
                w=m.Writer();m.customize(P,skill,w);got[f'customize {state} {skill}']=self.frozen(P)
        if os.environ.get('BMAD6_FROZEN_WRITE'):
            self.FIXTURE.parent.mkdir(exist_ok=True);self.FIXTURE.write_text(json.dumps(got,indent=1,sort_keys=True)+'\n')
        want=json.loads(self.FIXTURE.read_text())
        self.assertEqual(sorted(got),sorted(want))
        for state in got: self.assertEqual(got[state],want[state],state)
        self.assertIn('_bmad/custom/bmad-code-review.user.toml',want['customize custom-review bmad-code-review'])
        self.assertIn('_bmad/custom/bmad-build-auto.toml',want['empty']);self.assertIn('_bmad/config.toml',want['empty'])   # the fixture is of BMAD 6 writes

    def test_which_locks_mean_bmad_7(self):
        P=self.base/'lock';P.mkdir();lock=P/'skills-lock.json'
        def source(value): return json.dumps({'skills':{'bmad':{'source':value}}})
        seven=['bmad-code-org/BMAD-METHOD','BMAD-CODE-ORG/bmad-method','  bmad-code-org/BMAD-METHOD\n','https://github.com/bmad-code-org/BMAD-METHOD','HTTPS://GitHub.com/bmad-code-org/BMAD-METHOD.git',
               'git@github.com:bmad-code-org/BMAD-METHOD.git','bmad-code-org/BMAD-METHOD.GIT']
        six=['http://github.com/bmad-code-org/BMAD-METHOD','github.com/bmad-code-org/BMAD-METHOD','bmad-code-org/BMAD-METHOD/','https://github.com/bmad-code-org/BMAD-METHOD/',
             'bmad-code-org/BMAD-METHOD-fork','someone/BMAD-METHOD','bmad-code-org/BMAD','https://github.com/https://github.com/bmad-code-org/BMAD-METHOD',
             'https://github.com/git@github.com:bmad-code-org/BMAD-METHOD','bmad-code-org/BMAD-METHOD.git.git','https://gitlab.com/bmad-code-org/BMAD-METHOD','x bmad-code-org/BMAD-METHOD','']
        for value in seven: lock.write_text(source(value));self.assertEqual(m.bmad_generation(P),7,value)
        for value in six: lock.write_text(source(value));self.assertEqual(m.bmad_generation(P),6,value)
        for whole in ('{}','{"skills": []}','{"skills": {}}','{"skills": {"bmad": "bmad-code-org/BMAD-METHOD"}}','{"skills": {"bmad": {"source": 7}}}','{"skills": {"bmad": {}}}',
                      '{"skills": {"other": {"source": "bmad-code-org/BMAD-METHOD"}}}','{"bmad": {"source": "bmad-code-org/BMAD-METHOD"}}'):
            lock.write_text(whole);self.assertEqual(m.bmad_generation(P),6,whole)
        os.remove(lock);self.assertEqual(m.bmad_generation(P),6)
    def damaged(self,P):
        lock=P/'skills-lock.json';good=self.base/'good-lock.json';good.write_text(self.LOCK7)
        yield lambda:lock.write_text('{'),'cannot be read as JSON'
        yield lambda:lock.write_text('[]'),'does not hold a JSON object'
        yield lambda:lock.write_text('"bmad-code-org/BMAD-METHOD"'),'does not hold a JSON object'
        yield lambda:lock.write_bytes(b'\xef\xbb\xbf'+self.LOCK7.encode()),'cannot be read as JSON'
        yield lambda:lock.write_bytes(b'\xff\xfe{}'),'cannot be read as JSON'
        yield lambda:lock.write_text('['*200000),'cannot be read as JSON'
        yield lambda:lock.write_text('{"skills": {"bmad": {"source": NaN}}}'),'cannot be read as JSON'      # what Python's reader lets through
        yield lambda:lock.write_text('{"skills": {"bmad": {"source": "bmad-code-org/BMAD-METHOD"}}, "extra": Infinity}'),'cannot be read as JSON'
        yield lambda:lock.write_text('{"n": -Infinity}'),'cannot be read as JSON'
        yield lambda:os.symlink(good,lock),'is not a regular file'                      # a link, even to a good lock
        yield lambda:os.symlink(self.base/'nowhere',lock),'is not a regular file'       # and a dangling one
        yield lambda:lock.mkdir(),'is not a regular file'
        yield lambda:os.mkfifo(lock),'is not a regular file'
    def test_a_damaged_lock_stops_init_and_customize_before_anything(self):
        P=self.start('legacy');(P/'_bmad/bmm/config.yaml').write_text(': not yaml: [')            # would raise if it were read
        lock=P/'skills-lock.json'
        for make,say in self.damaged(P):
            make();before=_snapshot(P)
            for call in (lambda w:m.init(P,w),lambda w:m.customize(P,'bmad-build-auto',w)):
                w=m.Writer()
                with self.assertRaises(ValueError) as stop,contextlib.redirect_stdout(io.StringIO()): call(w)
                self.assertIn(say,str(stop.exception));self.assertIn(str(lock),str(stop.exception));self.assertIn("BMAD version cannot be told",str(stop.exception))
                self.assertEqual(w.changes,[]);self.assertEqual(_snapshot(P),before);self.assertFalse(os.path.lexists(m.ROOT/'backups'))
            os.rmdir(lock) if lock.is_dir() and not lock.is_symlink() else os.remove(lock)
        lock.write_text(self.LOCK7);before=_snapshot(P);real=Path.read_bytes                        # a regular lock that cannot be read
        def unreadable(path,*a,**kw):
            if Path(path).name=='skills-lock.json': raise PermissionError(13,'Permission denied',str(path))
            return real(path,*a,**kw)
        for call in (lambda w:m.init(P,w),lambda w:m.customize(P,'bmad-code-review',w)):
            w=m.Writer()
            with mock.patch.object(Path,'read_bytes',unreadable),self.assertRaises(ValueError) as stop,contextlib.redirect_stdout(io.StringIO()): call(w)
            self.assertIn('cannot be read as JSON',str(stop.exception));self.assertIn('Permission denied',str(stop.exception))
            self.assertEqual(w.changes,[]);self.assertEqual(_snapshot(P),before);self.assertFalse(os.path.lexists(m.ROOT/'backups'))
    def seven_against_six(self,build,drop,keep_links):
        # The same start twice, once with BMAD 7's lock: init must leave the two alike but for what the test names.
        six=self.base/'twin-six';seven=self.base/'twin-seven'
        for P in (six,seven): P.mkdir();build(P)
        (seven/'skills-lock.json').write_text(self.LOCK7);start=self.frozen(seven)
        self.init(six);said,w=self.init(seven)
        a=self.frozen(six);b=self.frozen(seven);settings=next(n for n in ('.executable-workflow.json','.agentic-flow.json') if n in b)
        expected={rel:value for rel,value in a.items() if not drop(rel)};expected.update(keep_links)
        expected['skills-lock.json']=start['skills-lock.json'];expected[settings]=b[settings]
        for rel in start:                                   # whatever the BMAD 7 project held under _bmad is as it was
            if rel=='_bmad' or rel.startswith('_bmad/'): expected[rel]=start[rel]
        self.assertEqual(b,expected)
        was=json.loads((six/settings).read_text());now=json.loads((seven/settings).read_text())
        self.assertEqual(now.pop('baseline'),"BMAD 7 (the project's own install; see skills-lock.json)");was.pop('baseline')
        self.assertEqual(json.loads(json.dumps(now).replace(str(seven),str(six))),was)
        self.assertEqual(said.count('is a BMAD 7 project: its BMAD files were left as they are, and the independent review is not yet configured'),1)
        again=_snapshot(seven);said2,w2=self.init(seven);self.assertEqual(_snapshot(seven),again);self.assertEqual(w2.changes,[])   # a second run changes nothing
        self.assertIn('is a BMAD 7 project',said2)
        return seven,b
    def test_init_on_a_bmad_7_project_with_its_skills_installed(self):
        def build(P):
            for name in ('bmad','bmad-build-auto','bmad-code-review'): self.real(self.A,name,P);self.pair(name,project=P)
            self.real(self.C,'deploy',P);(P/'_bmad/custom').mkdir(parents=True);(P/'_bmad/config.toml').write_text('[core]\nname = "seven"\n')
            (P/'_bmad/custom/bmad-build-auto.toml').write_text('[workflow]\nreview = "thorough"\n')
        under=lambda rel: rel.startswith('_bmad/')            # the twin got BMAD 6's scaffold and customization there; this one got nothing
        seven,after=self.seven_against_six(build,under,{})
        self.assertEqual((seven/'_bmad/custom/bmad-build-auto.toml').read_text(),'[workflow]\nreview = "thorough"\n')
        self.assertEqual(sorted(os.listdir(seven/'_bmad/custom')),['bmad-build-auto.toml']);self.assertEqual(after[f'{self.A}/deploy'],['link','../../.claude/skills/deploy'])
        self.assertNotIn(f'{self.C}/agentic-flow',after)       # it owns its BMAD skills: nothing of the workflow's is linked in (0d1)
    def test_init_on_a_bmad_7_project_whose_skills_are_not_installed_yet(self):
        def build(P):
            self.real(self.C,'deploy',P);self.link(self.C,'bmad-a',str(m.ROOT/'skills/bmad-a'),P)          # left by an earlier init, in one folder only
            (P/'_bmad/bmm').mkdir(parents=True);(P/'_bmad/bmm/config.yaml').write_text('user_name: Pat\n')
            (P/'.bmad-align').mkdir();(P/'.bmad-align/qa-runner.cjs').write_text('// old\n');(P/'.executable-workflow.json').write_text('{}\n')
        drop=lambda rel: rel.startswith('_bmad/') or Path(rel).name.startswith('bmad-') and rel.startswith(('.claude/skills/','.agents/skills/'))
        seven,after=self.seven_against_six(build,drop,{f'{self.C}/bmad-a':['link','<ROOT>/skills/bmad-a']})
        self.assertEqual(sorted(os.listdir(seven/self.C)),['agentic-flow','bmad-a','deploy','executable-workflow'])
        self.assertEqual(sorted(os.listdir(seven/self.A)),['agentic-flow','deploy','executable-workflow'])   # no twin for the leftover, no BMAD 6 skill
        self.assertEqual(sorted(os.listdir(seven/'_bmad')),['bmm']);self.assertIn('.executable-workflow.json',after);self.assertNotIn('.agentic-flow.json',after)
        (seven/'_bmad/bmm/config.yaml').write_text(': not yaml: [');self.init(seven)                          # the legacy file is not even read
        os.remove(seven/self.C/'bmad-a');os.symlink(str(self.base/'old/skills/bmad-a'),seven/self.C/'bmad-a');self.init(seven)
        self.assertEqual(os.readlink(seven/self.C/'bmad-a'),str(self.base/'old/skills/bmad-a'))              # nor is a link repointed
    def test_init_makes_no_bmad_folder_in_a_bmad_7_project_that_has_none(self):
        Q=self.base/'own-link7';Q.mkdir();(Q/'skills-lock.json').write_text(self.LOCK7);mine=self.skill(self.base/'mine/bmad-mine')
        self.link(self.C,'bmad-mine',str(mine),Q);self.init(Q)                                    # a person's own link is not the workflow's: Codex gets it too
        self.assertTrue((Q/self.A/'bmad-mine').is_symlink())
        P=self.base/'bare7';P.mkdir();(P/'skills-lock.json').write_text(self.LOCK7);self.init(P)
        self.assertFalse(os.path.lexists(P/'_bmad'));self.assertTrue((P/'.agentic-flow.json').is_file());self.assertTrue((P/'AGENTS.md').is_file())
        self.assertEqual(sorted(os.listdir(P/self.A)),['agentic-flow','executable-workflow'])
    def test_customize_refuses_a_bmad_7_project(self):
        P=self.base/'c7';(P/'_bmad/custom').mkdir(parents=True);(P/'skills-lock.json').write_text(self.LOCK7);before=_snapshot(P)
        for skill in ('bmad-build-auto','bmad-code-review'):
            w=m.Writer()
            with self.assertRaises(ValueError) as stop: m.customize(P,skill,w)
            self.assertIn(str(P),str(stop.exception));self.assertIn('BMAD 7 project',str(stop.exception));self.assertIn('not supported yet',str(stop.exception))
            self.assertEqual(w.changes,[]);self.assertEqual(_snapshot(P),before)
    def test_documents_describe_bmad_7(self):
        flat=lambda path:' '.join(path.read_text().split())
        text=flat(SOURCE/'README.md')
        for word in ('skills-lock.json','BMAD 7','bmad-code-org/BMAD-METHOD','not yet configured'): self.assertIn(word,text)
        self.assertIn('BMAD 7',flat(SOURCE.parent/'README.md'));self.assertIn('\n149. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())


# ---- Story A2: the review in a BMAD 7 project's own configuration, checked by BMAD's resolver ----
class Bmad7Review(SkillsCase):
    # The fixtures are BMAD 7.2.1's own resolver and the two skills' own customize.toml
    # (bmad-code-org/BMAD-METHOD at 466d3822ba28eeff215d08a52500b2aa4df06cf3, MIT; see fixtures/bmad7/NOTICE.md).
    F=SOURCE/'tests/fixtures/bmad7';LOCK7=Bmad7Recognise.LOCK7;SKILLS=('bmad-build-auto','bmad-code-review')
    BUILTIN={'quick_lenses':['quick'],'thorough_lenses':['blind-hunter','edge-case-hunter','verification-gap','intent-alignment']}
    def seven(self,name='seven',where='.agents/skills'):
        P=self.base/name;P.mkdir();(P/'skills-lock.json').write_text(self.LOCK7)
        for skill in self.SKILLS:
            d=P/where/skill;d.mkdir(parents=True);(d/'SKILL.md').write_text(f'---\nname: {skill}\n---\n');shutil.copy(self.F/f'{skill}.customize.toml',d/'customize.toml')
        (P/'_bmad/scripts').mkdir(parents=True)
        for n in ('resolve_customization.py','config_utils.py'): shutil.copy(self.F/n,P/'_bmad/scripts'/n)
        (P/'_bmad/config.toml').write_text('[core]\nproject_name = "seven"\n');return P
    def team(self,P,skill,text,end='.toml',raw=False):
        path=P/'_bmad/custom'/f'{skill}{end}';path.parent.mkdir(exist_ok=True)
        path.write_bytes(text if raw else text.encode());return path
    def init(self,P):
        out=io.StringIO()
        with contextlib.redirect_stdout(out): w=m.Writer();m.init(P,w);w.finish()
        return out.getvalue(),w
    def resolved(self,P,skill,where='.agents/skills'):
        done=subprocess.run([sys.executable,str(P/'_bmad/scripts/resolve_customization.py'),'--skill',str(P/where/skill),'--project-root',str(P)],capture_output=True,text=True,cwd=P)
        return json.loads(done.stdout)['workflow']
    def effective(self,P,skill,where='.agents/skills'):
        flow=self.resolved(P,skill,where)
        for name,builtin in self.BUILTIN.items():
            ours=[l for l in flow[name] if l['id']=='executable-codex-qa']
            self.assertEqual(len(ours),1);self.assertEqual(ours[0]['instruction'],m.review_recipe());self.assertNotIn('when',ours[0])
            self.assertEqual([l['id'] for l in flow[name] if l['id'] in builtin and l['instruction']==''],builtin,(skill,name))
        return flow
    def refused(self,P,*says,call=None):
        # The run must raise, name what the test expects, and leave the project, the record folder and the writer as they were.
        before=_snapshot(P);kept=_snapshot(m.ROOT/'backups');w=m.Writer()
        with self.assertRaises(ValueError) as stop,contextlib.redirect_stdout(io.StringIO()): (call or (lambda w:m.init(P,w)))(w)
        for say in says: self.assertIn(say,str(stop.exception))
        self.assertEqual(_snapshot(P),before,str(stop.exception));self.assertEqual(w.changes,[]);self.assertEqual(_snapshot(m.ROOT/'backups'),kept)
        return str(stop.exception)

    def test_the_recipe_is_the_one_bmad_6_gets(self):
        P=self.base/'six';P.mkdir();w=m.Writer();m.customize(P,'bmad-build-auto',w)
        six=tomllib.loads((P/'_bmad/custom/bmad-build-auto.toml').read_text())['workflow']['review_layers']
        self.assertEqual([l['instruction'] for l in six if l['id']=='executable-codex-qa'],[m.review_recipe()]);self.assertIn('agentic-flow qa-file',m.review_recipe())
    def test_a_ready_project_gets_the_review_checked_by_bmad_itself(self):
        for where in ('.agents/skills','.claude/skills'):
            P=self.seven('at-'+where.split('/')[0].strip('.'),where);start=_snapshot(P)
            said,w=self.init(P)
            self.assertIn(f"{P} is a BMAD 7 project: the independent review is configured in its team files for bmad-build-auto and bmad-code-review, and checked by BMAD's resolver",said)
            self.assertNotIn('not yet configured',said)
            for skill in self.SKILLS:
                flow=self.effective(P,skill,where);self.assertEqual(flow['review'],'quick' if skill=='bmad-build-auto' else 'thorough')
                text=(P/'_bmad/custom'/f'{skill}.toml').read_text()
                self.assertTrue(text.startswith(m.B7_START+'\n'));self.assertTrue(text.endswith(m.B7_END+'\n'))
            after=_snapshot(P)
            self.assertEqual(sorted(k for k in after if k.startswith('_bmad/') and k not in start),['_bmad/custom','_bmad/custom/bmad-build-auto.toml','_bmad/custom/bmad-code-review.toml'])
            self.assertEqual({k:v for k,v in after.items() if k.startswith('_bmad/') and k in start},{k:v for k,v in start.items() if k.startswith('_bmad/')})   # BMAD's own files as they were
            recorded=[c['path'] for c in w.changes if '/_bmad/' in c['path']];self.assertEqual(sorted(recorded),sorted(str(P/'_bmad/custom'/f'{s}.toml') for s in self.SKILLS))
            self.assertEqual(json.loads((P/'.agentic-flow.json').read_text())['baseline'],"BMAD 7 (the project's own install; see skills-lock.json)")
            said2,w2=self.init(P);self.assertEqual(_snapshot(P),after);self.assertEqual(w2.changes,[]);self.assertIn("checked by BMAD's resolver",said2)   # a second run
            (P/'_bmad/custom/bmad-code-review.user.toml').write_text('[workflow]\nreview = "none"\n')                                     # and it checks again each time
            self.refused(P,'bmad-code-review: workflow.review is \'none\'')
    def test_a_project_that_is_not_ready_is_left_as_a1_leaves_it(self):
        cases={'no-skill':lambda P:shutil.rmtree(P/'.agents/skills/bmad-code-review'),'no-shipped':lambda P:os.remove(P/'.agents/skills/bmad-build-auto/customize.toml'),
               'no-resolver':lambda P:os.remove(P/'_bmad/scripts/resolve_customization.py'),'no-config':lambda P:os.remove(P/'_bmad/config.toml'),
               'linked-skill':lambda P:(os.rename(P/'.agents/skills/bmad-build-auto',P/'kept'),os.symlink(P/'kept',P/'.agents/skills/bmad-build-auto'))}
        for name,spoil in cases.items():
            P=self.seven(name);spoil(P);under={k:v for k,v in _snapshot(P).items() if k.startswith('_bmad')}
            said,w=self.init(P);self.assertIn('is a BMAD 7 project: its BMAD files were left as they are, and the independent review is not yet configured',said)
            self.assertIn({'no-skill':'the skill bmad-code-review is not installed','no-shipped':'none of the building skills (bmad-build, bmad-build-auto, bmad-agent-dev) is installed','linked-skill':'none of the building skills (bmad-build, bmad-build-auto, bmad-agent-dev) is installed',
                           'no-resolver':"BMAD's resolver is missing",'no-config':"BMAD's configuration is missing"}[name],said)
            self.assertEqual({k:v for k,v in _snapshot(P).items() if k.startswith('_bmad')},under);self.assertTrue((P/'AGENTS.md').is_file())
            said=self.refused(P,'BMAD 7 project','not ready for the review','not supported yet',call=lambda w:m.customize(P,'bmad-build-auto',w))
    def test_a_teams_own_content_is_kept_byte_for_byte(self):
        P=self.seven();mine=(b'\xef\xbb\xbf# team notes\r\n[workflow]\r\nreview = "thorough"\r\npersistent_facts = ["be kind"]\r\n\r\n[[workflow.quick_lenses]]\r\nid = "team-quick"\r\ninstruction = "look"\r\n'
                             b'\r\n[[workflow.thorough_lenses]]\r\nid = "team-deep"\r\ninstruction = "look hard"\r\nwhen = "always"  \t')
        path=self.team(P,'bmad-build-auto',mine,raw=True);os.chmod(path,0o640)
        old=self.team(P,'bmad-code-review','# keep\n[workflow]\non_complete = "say done"\n\n# executable-workflow:start\n[[workflow.review_layers]]\nid = "executable-codex-qa"\ninstruction = "old"\n# executable-workflow:end\n')
        self.init(P)
        got=path.read_bytes();self.assertTrue(got.startswith(mine+b'\r\n\r\n'+m.B7_START.encode()+b'\r\n'));self.assertNotIn(b'\n',got.replace(b'\r\n',b''));self.assertEqual(stat.S_IMODE(os.stat(path).st_mode),0o640)
        flow=self.effective(P,'bmad-build-auto');self.assertEqual(flow['review'],'thorough');self.assertEqual(flow['persistent_facts'],['be kind'])
        self.assertIn('team-quick',[l['id'] for l in flow['quick_lenses']]);self.assertEqual([l['when'] for l in flow['thorough_lenses'] if l['id']=='team-deep'],['always'])
        text=old.read_text();self.assertTrue(text.startswith('# keep\n[workflow]\non_complete = "say done"\n\n'+m.B7_START+'\n'));self.assertNotIn('review_layers',text)   # BMAD 6's block is gone
        self.assertEqual(self.effective(P,'bmad-code-review')['on_complete'],'say done')
        before=_snapshot(P);self.init(P);self.assertEqual(_snapshot(P),before)
    def test_whatever_defeats_the_review_stops_the_run_and_says_where(self):
        lens=lambda name,body: f'[[workflow.{name}]]\n{body}\n'
        cases=[('team review none',('bmad-build-auto','.toml','[workflow]\nreview = "none"\n'),"bmad-build-auto: workflow.review is 'none'"),
               ('auto for code review',('bmad-code-review','.toml','[workflow]\nreview = "auto"\n'),"bmad-code-review: workflow.review is 'auto'; it must be one of quick, thorough"),
               ('personal review none',('bmad-code-review','.user.toml','[workflow]\nreview = "none"\n'),"workflow.review is 'none'"),
               ('personal re-enables',('bmad-build-auto','.user.toml',lens('thorough_lenses','id = "blind-hunter"\ninstruction = "hunt"')),'workflow.thorough_lenses: the built-in lens blind-hunter is switched on again'),
               ('personal blanks ours',('bmad-build-auto','.user.toml',lens('quick_lenses','id = "executable-codex-qa"\ninstruction = ""')),'workflow.quick_lenses: the review lens executable-codex-qa does not have the review as its instruction'),
               ('personal conditions ours',('bmad-code-review','.user.toml',lens('thorough_lenses','id = "executable-codex-qa"\ninstruction = '+json.dumps(m.review_recipe())+'\nwhen = ""')),'has a `when` condition'),
               ('bmad 6 personal leftover',('bmad-build-auto','.user.toml',lens('review_layers','id = "executable-codex-qa"\ninstruction = "x"')),"BMAD's check: unknown customization key `workflow.review_layers`"),
               ('team unknown key',('bmad-code-review','.toml','[workflow]\nbogus = 1\n'),"BMAD's check: unknown customization key `workflow.bogus`"),
               ('personal wrong type',('bmad-code-review','.user.toml','[workflow]\nreview = 7\n'),"`workflow.review` expected str, got int (file "),
               ('team rule',('rules','.toml','[[rules]]\nmatch = "bmad-build-auto"\n[rules.workflow]\nreview = "none"\n'),None),
               ('personal rule',('rules','.user.toml','[[rules]]\nmatch = "bmad-*"\n[rules.workflow]\nreview = "none"\n'),None)]
        for name,(skill,end,text),say in cases:
            P=self.seven(name.replace(' ','-'));path=self.team(P,skill,text,end)
            if say is None:   # a rules file: first that BMAD itself reads the rule as the test wrote it
                self.assertEqual(self.resolved(P,'bmad-build-auto')['review'],'none',name)
                say="workflow.review is 'none'"
            said=self.refused(P,say,f'The independent review is not effective in {P}, so nothing was written there','Files to look at:',str(path))
            os.remove(path);self.init(P)                                         # put right, it goes through
    def test_an_outer_workspace_root_that_defeats_the_review_stops_the_run(self):
        # BMAD also reads a `_bmad` root in a folder above the project (a workspace). What it holds counts like any other layer.
        lens=lambda name,body: f'[[workflow.{name}]]\n{body}\n'
        cases=[('team review none','bmad-build-auto.toml','[workflow]\nreview = "none"\n',"workflow.review is 'none'"),
               ('personal review none','bmad-code-review.user.toml','[workflow]\nreview = "none"\n',"workflow.review is 'none'"),
               ('rule review none','rules.toml','[[rules]]\nmatch = "bmad-*"\n[rules.workflow]\nreview = "none"\n',"workflow.review is 'none'"),
               ('personal extra lens kept','bmad-build-auto.user.toml',lens('thorough_lenses','id = "theirs"\ninstruction = "also this"'),None)]
        for index,(name,file,text,say) in enumerate(cases):
            ws=self.base/f'ws{index}';(ws/'_bmad/custom').mkdir(parents=True);P=self.seven(f'ws{index}/seven');outer=ws/'_bmad/custom'/file;outer.write_text(text)
            skill='bmad-code-review' if 'code-review' in file else 'bmad-build-auto'
            self.assertEqual(self.resolved(P,skill)['review']=='none',say is not None,name)   # BMAD itself reads the outer file
            if say is None:
                above=_snapshot(ws/'_bmad');self.init(P);flow=self.effective(P,skill)
                self.assertEqual([l['instruction'] for l in flow['thorough_lenses'] if l['id']=='theirs'],['also this']);self.assertEqual(_snapshot(ws/'_bmad'),above,name);continue
            above=_snapshot(ws/'_bmad');self.refused(P,say,'Files to look at:',str(outer));self.assertEqual(_snapshot(ws/'_bmad'),above,name)
            os.remove(outer);self.init(P);self.effective(P,skill);self.assertEqual(_snapshot(ws/'_bmad'),{k:v for k,v in above.items() if not k.endswith(file)},name)
    def test_a_team_file_that_is_not_in_order_is_refused_before_anything_is_written(self):
        block=lambda:'\n'+m.bmad7_block(('lenses',{'quick_lenses':['quick'],'thorough_lenses':[]}))
        cases=[('inline list','[workflow]\nquick_lenses = []\n','Write those lists as tables, not inline'),
               ('own review lens','[[workflow.quick_lenses]]\nid = "executable-codex-qa"\ninstruction = ""\n',"has its own entry for the lens 'executable-codex-qa' in workflow.quick_lenses"),
               ('own built-in','[[workflow.thorough_lenses]]\nid = "blind-hunter"\ninstruction = "on again"\n',"has its own entry for the lens 'blind-hunter' in workflow.thorough_lenses"),
               ('built-in in the other list','[[workflow.quick_lenses]]\nid = "blind-hunter"\ninstruction = "here instead"\n',"has its own entry for the lens 'blind-hunter' in workflow.quick_lenses"),
               ('not toml','[workflow\n','is not valid TOML'),
               ('two starts',m.B7_START+'\n'+m.B7_START+'\n'+m.B7_END+'\n','are not one pair in order'),
               ('end only','[workflow]\n'+m.B7_END+'\n','are not one pair in order'),
               ('wrong order',m.B7_END+'\n'+m.B7_START+'\n','are not one pair in order'),
               ('old pair broken','# executable-workflow:start\n[workflow]\n','are not one pair in order'),
               ('content after','[workflow]\n'+block()+'when = "never"\n','there is content after # agentic-flow:review:end')]
        for name,text,say in cases:
            P=self.seven(name.replace(' ','-'));path=self.team(P,'bmad-build-auto',text);self.refused(P,say,str(path))
        P=self.seven('not-utf8');path=self.team(P,'bmad-code-review',b'\xff\xfe[workflow]\n',raw=True);self.refused(P,'is not UTF-8',str(path))
        (self.base/'elsewhere').mkdir();outside=self.base/'elsewhere/team.toml';outside.write_text('[workflow]\n')
        for name,make,say in (('linked bmad',lambda P:(os.rmdir(P/'_bmad/custom'),os.rename(P/'_bmad',self.base/'elsewhere/bmad'),os.symlink(self.base/'elsewhere/bmad',P/'_bmad')),f'_bmad is a symlink'),
                              ('linked file',lambda P:os.symlink(outside,P/'_bmad/custom/bmad-build-auto.toml'),'is a symlink'),
                              ('dangling file',lambda P:os.symlink(self.base/'nowhere',P/'_bmad/custom/bmad-build-auto.toml'),'is a symlink'),
                              ('folder there',lambda P:(P/'_bmad/custom/bmad-build-auto.toml').mkdir(),'is not a regular file'),
                              ('linked custom',lambda P:(os.rmdir(P/'_bmad/custom'),os.symlink(self.base/'elsewhere',P/'_bmad/custom')),'is a symlink')):
            P=self.seven(name.replace(' ','-'));(P/'_bmad/custom').mkdir();make(P);self.refused(P,say)
        self.assertEqual(outside.read_text(),'[workflow]\n');self.assertEqual(sorted(os.listdir(self.base/'elsewhere')),['bmad','team.toml'])
        self.assertFalse(os.path.lexists(self.base/'elsewhere/bmad/custom'))
    def test_a_resolver_that_misbehaves_and_a_write_that_fails_leave_the_project_as_it_was(self):
        for name,script,say in (('exits','import sys\nsys.stderr.write("boom\\n")\nraise SystemExit(4)\n',"BMAD's resolver gave no result (exit 4: boom)"),
                                ('garbage','print("not json")\n',"BMAD's resolver gave no result (exit 0)"),
                                ('wrong shape','import json\nprint(json.dumps({"ok": True, "checked_files": []}))\n',"BMAD's resolver gave no workflow settings"),
                                ('slow','import time\ntime.sleep(30)\n',"BMAD's resolver did not finish in 1 seconds")):
            P=self.seven(name);self.team(P,'bmad-code-review','[workflow]\non_complete = "x"\n');(P/'_bmad/scripts/resolve_customization.py').write_text(script)
            with mock.patch.object(m,'RESOLVER_SECONDS',1): said=self.refused(P,say,str(P/'_bmad/custom/bmad-code-review.toml'))
            self.assertFalse(os.path.lexists(P/'_bmad/custom/bmad-build-auto.toml'))
        P=self.seven('second-write-fails');real=os.replace
        def replace(a,b,*k,**kw):
            if str(b).endswith('bmad-code-review.toml'): raise OSError(28,'No space left on device',str(b))
            return real(a,b,*k,**kw)
        before=_snapshot(P);w=m.Writer()
        with mock.patch.object(m.os,'replace',replace),self.assertRaises(OSError),contextlib.redirect_stdout(io.StringIO()): m.init(P,w)
        self.assertEqual(_snapshot(P),before);self.assertEqual(w.changes,[]);self.assertFalse(os.path.lexists(P/'_bmad/custom'))    # the folder it made is gone too
        self.assertFalse(os.path.lexists(m.ROOT/'backups'))
        for fail_at in (1,2):                                                        # the record itself: the backup copy of each file in turn
            P=self.seven(f'record-fails-{fail_at}')
            for skill in self.SKILLS: self.team(P,skill,'[workflow]\non_complete = "x"\n')
            before=_snapshot(P);w=m.Writer();real_write=Path.write_bytes;seen=[]
            def write_bytes(path,data):
                if str(path).startswith(str(m.ROOT/'backups')):
                    seen.append(path)
                    if len(seen)==fail_at: raise OSError(28,'No space left on device',str(path))
                return real_write(path,data)
            with mock.patch.object(Path,'write_bytes',write_bytes),self.assertRaises(OSError),contextlib.redirect_stdout(io.StringIO()): m.init(P,w)
            self.assertEqual(_snapshot(P),before);self.assertEqual(w.changes,[])
            self.assertEqual([p for p in (m.ROOT/'backups').rglob('*') if p.is_file()],[])   # no copy of a file that was not changed in the end
            shutil.rmtree(m.ROOT/'backups')
        P=self.seven('own-temporary');self.team(P,'bmad-build-auto','[workflow]\nreview = "none"\n')
        theirs=P/'_bmad/custom/bmad-build-auto.toml.agentic-flow-new';theirs.write_text('not ours')   # a name an earlier version would have taken
        self.refused(P,"workflow.review is 'none'");self.assertEqual(theirs.read_text(),'not ours')
        P=self.seven('interrupted')
        def interrupt(*a,**k): raise KeyboardInterrupt()
        before=_snapshot(P)
        with mock.patch.object(m,'bmad7_effective',interrupt),self.assertRaises(KeyboardInterrupt),contextlib.redirect_stdout(io.StringIO()): m.init(P,m.Writer())
        self.assertEqual(_snapshot(P),before)
    def test_customize_alone_does_one_skill_with_the_same_check(self):
        P=self.seven();w=m.Writer();m.customize(P,'bmad-code-review',w)
        self.assertEqual(sorted(os.listdir(P/'_bmad/custom')),['bmad-code-review.toml']);self.effective(P,'bmad-code-review')
        self.team(P,'bmad-build-auto','[workflow]\nreview = "none"\n')
        self.refused(P,"bmad-build-auto: workflow.review is 'none'",call=lambda w:m.customize(P,'bmad-build-auto',w))
    def test_documents_describe_the_review_in_bmad_7(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            for word in ("BMAD's resolver",'agentic-flow:review:start','never edit'): self.assertIn(word,text)
        self.assertIn('\n150. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())
        self.assertIn('workflow/tests/fixtures/bmad7',(SOURCE.parent/'THIRD_PARTY_NOTICES.md').read_text());self.assertIn('466d3822ba28eeff215d08a52500b2aa4df06cf3',(self.F/'NOTICE.md').read_text())




class Bmad7ReviewLevels(SkillsCase):
    # BMAD 7.3 changed how bmad-code-review takes a review: levels with a prompt each, in place of two lists of
    # lenses. The fixture is that skill's own customize.toml at bmad-code-org/BMAD-METHOD 2047f07bc848a1f92fa28790237092cf3d260427
    # (MIT; fixtures/bmad7/NOTICE.md); bmad-build-auto still ships the two lists. BMAD's real resolver is run.
    F=Bmad7Review.F;LOCK7=Bmad7Review.LOCK7;SKILLS=Bmad7Review.SKILLS;CODES=['low','medium','high']
    team=Bmad7Review.team;init=Bmad7Review.init;resolved=Bmad7Review.resolved;refused=Bmad7Review.refused
    def seven(self,name='seven'):
        P=Bmad7Review.seven(self,name);shutil.copy(self.F/'bmad-code-review.levels.customize.toml',P/'.agents/skills/bmad-code-review/customize.toml');return P
    def levels(self,P):
        return self.resolved(P,'bmad-code-review')['review_levels']
    def test_every_shipped_level_runs_the_review_and_bmads_check_passes(self):
        P=self.seven();said,w=self.init(P);self.assertIn('checked by BMAD\'s resolver',said)
        self.assertEqual([(l['code'],l['prompt']==m.review_recipe(),l['model']) for l in self.levels(P)],[(c,True,'') for c in self.CODES])
        flow=self.resolved(P,'bmad-code-review');self.assertEqual(flow['review'],'medium')                 # BMAD's own default, untouched: it names a level that runs the review
        done=subprocess.run([sys.executable,str(P/'_bmad/scripts/resolve_customization.py'),'--skill',str(P/'.agents/skills/bmad-code-review'),'--project-root',str(P),'--check'],capture_output=True,text=True,cwd=P)
        self.assertEqual((done.returncode,json.loads(done.stdout)['ok']),(0,True),done.stdout)
        text=(P/'_bmad/custom/bmad-code-review.toml').read_text();self.assertEqual(text.count('[[workflow.review_levels]]'),3);self.assertNotIn('lenses',text)
        Bmad7Review.BUILTIN and self.assertIn('[[workflow.quick_lenses]]',(P/'_bmad/custom/bmad-build-auto.toml').read_text())   # the other skill keeps its own shape
        before=_snapshot(P);said,w=self.init(P);self.assertEqual(_snapshot(P),before);self.assertEqual([c for c in w.changes if '_bmad' in str(c)],[])   # a second run changes nothing
    def test_the_shape_is_read_from_the_skill_and_an_unknown_one_writes_nothing(self):
        P=self.seven();f=P/'.agents/skills/bmad-code-review'
        self.assertEqual(m.bmad7_shape(f),('levels',self.CODES));self.assertEqual(m.bmad7_shape(P/'.agents/skills/bmad-build-auto')[0],'lenses')
        shipped=f/'customize.toml';text=shipped.read_text()
        for name,changed,say in (('renamed',text.replace('review_levels','review_tiers'),'not ones this version of agentic-flow knows'),
                                 ('no code',text.replace('code = "low"','name = "low"'),'not a list of levels with a code and a prompt each'),
                                 ('same code twice',text.replace('code = "high"','code = "low"'),'not a list of levels'),
                                 ('no prompt',text.replace('prompt = "Read `{skill-root}/references/review-medium.md` fully and follow it."','steps = 3'),'not a list of levels'),
                                 ('not toml','[workflow\n','cannot be read')):
            shipped.write_text(changed);said=self.refused(P,say);self.assertIn('bmad-code-review',said,name)
            self.assertFalse((P/'_bmad/custom').exists(),name)                                             # nor the other skill's file: both or neither
        shipped.write_text(text.replace('review_levels','review_tiers'));self.assertIn('review settings found:',self.refused(P,'afp update'))
    def test_what_would_go_round_the_review_stops_the_run(self):
        level=lambda code,prompt:f'[[workflow.review_levels]]\ncode = "{code}"\nprompt = "{prompt}"\n'
        cases=[('team restates a shipped level','bmad-code-review.toml',level('medium','just skim it'),"its own entry for the review level 'medium'"),
               ('team adds a level of its own','bmad-code-review.toml',level('xhigh','skim harder'),"the level 'xhigh' runs something other than the review"),
               ('personal file switches a level back','bmad-code-review.user.toml',level('high','my own way'),"the level 'high' runs something other than the review"),
               ('personal file switches every level off','bmad-code-review.user.toml',''.join(level(c,'') for c in self.CODES),"is active 0 times"),
               ('review names a level that is off','bmad-code-review.user.toml','[workflow]\nreview = "none"\n',"workflow.review is 'none', which is not an active review level"),
               ('a rule for every skill','rules.toml','[[rules]]\nmatch = "bmad-*"\n[rules.workflow]\nreview = "off"\n',"workflow.review is 'off'"),
               ('a reviewer model for every level','bmad-code-review.user.toml','[workflow]\nreview_model = "sonnet"\n',"workflow.review_model is 'sonnet'; it must be empty"),
               ('a model on one level, with the review as its prompt','bmad-code-review.user.toml','[[workflow.review_levels]]\ncode = "high"\nmodel = "haiku"\nprompt = '+json.dumps(m.review_recipe())+'\n',"the level 'high' names a model ('haiku')"),
               ('a field that is not text','bmad-code-review.user.toml','[[workflow.review_levels]]\ncode = "high"\nmodel = 123\nprompt = '+json.dumps(m.review_recipe())+'\n',"not a level with text fields only"),
               ('review is not a word','bmad-code-review.user.toml','[workflow]\nreview = ["medium"]\n',"workflow.review is ['medium']")]
        for index,(name,file,text,say) in enumerate(cases):
            P=self.seven(f's{index}');(P/'_bmad/custom').mkdir();(P/'_bmad/custom'/file).write_text(text)
            said=self.refused(P,say);self.assertIn('bmad-code-review',said,name)
            self.assertEqual(sorted(x.name for x in (P/'_bmad/custom').iterdir()),[file],name)             # nothing of ours was left behind, for either skill
    def test_what_does_not_go_round_it_is_left_alone(self):
        P=self.seven();team='[workflow]\nfixes = "handoff"\nreview = "thorough"\nextra_review_lenses = ["no TODO comments"]\n\n[[workflow.high_lenses]]\nid = "ours"\ninstruction = "also this"\n'
        self.team(P,'bmad-code-review',team);self.team(P,'bmad-code-review','[workflow]\ninteractive = false\n',end='.user.toml');self.init(P)
        flow=self.resolved(P,'bmad-code-review');self.assertEqual((flow['fixes'],flow['review'],flow['interactive'],flow['extra_review_lenses']),('handoff','thorough',False,['no TODO comments']))
        self.assertTrue(all(l['prompt']==m.review_recipe() for l in flow['review_levels']));self.assertTrue((P/'_bmad/custom/bmad-code-review.toml').read_text().startswith(team))
    def test_a_project_moves_from_the_old_shape_to_the_new_one(self):
        P=Bmad7Review.seven(self);self.init(P);old=(P/'_bmad/custom/bmad-code-review.toml').read_text();self.assertIn('[[workflow.quick_lenses]]',old)
        shutil.copy(self.F/'bmad-code-review.levels.customize.toml',P/'.agents/skills/bmad-code-review/customize.toml')   # BMAD updated the skill
        said,w=self.init(P);new=(P/'_bmad/custom/bmad-code-review.toml').read_text()
        self.assertNotIn('lenses',new);self.assertEqual(new.count('[[workflow.review_levels]]'),3);self.assertEqual(new.count(m.B7_START),1)
        self.assertTrue(all(l['prompt']==m.review_recipe() for l in self.levels(P)))
    def agent_dev(self,P):
        d=P/'.agents/skills/bmad-agent-dev';d.mkdir();(d/'SKILL.md').write_text('---\nname: bmad-agent-dev\n---\n');shutil.copy(self.F/'bmad-agent-dev.customize.toml',d/'customize.toml');return d
    def test_the_new_builder_gets_the_review_too_and_its_skip_level_runs_it(self):
        P=self.seven();d=self.agent_dev(P);said,w=self.init(P);self.assertIn('bmad-build-auto and bmad-agent-dev and bmad-code-review',said)
        levels=self.resolved(P,'bmad-agent-dev')['review_levels']
        self.assertEqual([(l['code'],l['prompt']==m.review_recipe()) for l in levels],[(c,True) for c in ('none','low','medium','high')])   # "none" skipped the review as shipped
        self.assertNotIn('NOT COVERED',said)
        (P/'_bmad/custom/bmad-agent-dev.user.toml').write_text('[workflow]\nreview = "quick"\n')                       # an alias only bmad-code-review has
        self.assertIn("bmad-agent-dev: workflow.review is 'quick', which is not an active review level",self.refused(P));os.remove(P/'_bmad/custom/bmad-agent-dev.user.toml')
        (P/'_bmad/custom/bmad-code-review.user.toml').write_text('[workflow]\nreview = "quick"\n');self.init(P);os.remove(P/'_bmad/custom/bmad-code-review.user.toml')
        shutil.rmtree(P/'.agents/skills/bmad-build-auto');self.assertEqual(m.bmad7_missing(P),[])                      # the retiring builder gone: still ready
        said,w=self.init(P);self.assertIn('bmad-agent-dev and bmad-code-review',said);self.assertNotIn('bmad-build-auto',said)
        (P/'_bmad/custom/bmad-agent-dev.user.toml').write_text('[[workflow.review_levels]]\ncode = "none"\nprompt = "Skip review"\n')
        self.assertIn("bmad-agent-dev: workflow.review_levels: the level 'none' runs something other than the review",self.refused(P))
    def test_a_broken_hook_file_stops_init_before_anything_is_written(self):
        P=self.seven();(P/'.codex').mkdir(exist_ok=True);(P/'.codex/hooks.json').write_text('{not json')
        self.assertIn('nothing was changed',self.refused(P,'is not valid JSON'))
    def test_bmad_build_is_a_builder_too(self):
        P=self.seven();d=P/'.agents/skills/bmad-build';d.mkdir();(d/'SKILL.md').write_text('---\nname: bmad-build\n---\n');shutil.copy(self.F/'bmad-build.customize.toml',d/'customize.toml')
        said,w=self.init(P);self.assertIn('bmad-build and bmad-build-auto and bmad-code-review',said);self.assertNotIn('NOT COVERED',said)
        flow=self.resolved(P,'bmad-build')
        for name in ('quick_lenses','thorough_lenses'):
            self.assertEqual([l['id'] for l in flow[name] if l['instruction']],['executable-codex-qa'],name)
        (P/'_bmad/custom/bmad-build.user.toml').write_text('[workflow]\nreview = "none"\n');self.assertIn("bmad-build: workflow.review is 'none'",self.refused(P))
    def test_two_real_copies_of_a_skill_must_ship_the_same_settings(self):
        P=self.seven();twin=P/'.claude/skills/bmad-code-review';twin.mkdir(parents=True);(twin/'SKILL.md').write_text('---\nname: bmad-code-review\n---\n')
        shipped=(P/'.agents/skills/bmad-code-review/customize.toml').read_text();(twin/'customize.toml').write_text(shipped);self.init(P)
        (twin/'customize.toml').write_text(shipped+'\n[[workflow.review_levels]]\ncode = "xhigh"\nprompt = "their own way"\n')
        self.assertIn('installed twice with different settings',self.refused(P))
    def test_a_level_code_in_another_script_is_written_as_it_is(self):
        P=self.seven();shipped=P/'.agents/skills/bmad-code-review/customize.toml';shipped.write_text(shipped.read_text().replace('code = "high"','code = "high-\U0001F50D"'))
        self.init(P);self.assertEqual([l['code'] for l in self.levels(P)],['low','medium','high-\U0001F50D']);self.assertTrue(all(l['prompt']==m.review_recipe() for l in self.levels(P)))
    def test_a_skill_with_review_settings_this_version_does_not_manage_is_named(self):
        P=self.seven();other=P/'.agents/skills/bmad-new-builder';other.mkdir();(other/'SKILL.md').write_text('---\nname: bmad-new-builder\n---\n')
        shutil.copy(self.F/'bmad-agent-dev.customize.toml',other/'customize.toml')
        plain=P/'.agents/skills/bmad-help';plain.mkdir();(plain/'SKILL.md').write_text('---\nname: bmad-help\n---\n');(plain/'customize.toml').write_text('[workflow]\nicon = "x"\n')
        odd=P/'.agents/skills/bmad-odd';odd.mkdir();(odd/'SKILL.md').write_text('---\nname: bmad-odd\n---\n');(odd/'customize.toml').write_text('[workflow]\nreview = "x"\n[[workflow.review_tiers]]\ncode = "a"\n')
        doc=P/'.agents/skills/bmad-review';doc.mkdir();(doc/'SKILL.md').write_text('---\nname: bmad-review\n---\n');(doc/'customize.toml').write_text('[workflow]\nreview_guidance = []\n[[workflow.lenses]]\ncode = "adversarial"\n')
        self.assertEqual(m.bmad7_unmanaged(P),['bmad-new-builder','bmad-odd']);shutil.rmtree(odd);shutil.rmtree(doc)   # the document reviewer is not a gate                       # a shape nobody knows yet is named too
        self.assertEqual(m.bmad7_unmanaged(P),['bmad-new-builder']);said,w=self.init(P)
        self.assertIn('NOT COVERED: bmad-new-builder',said);self.assertIn('afp update',said);self.assertFalse((P/'_bmad/custom/bmad-new-builder.toml').exists())
    def test_bmad_6_files_left_by_an_upgrade_mean_not_ready_until_bmads_setup_has_run(self):
        P=self.seven();(P/'_bmad/_config').mkdir();(P/'_bmad/_config/manifest.yaml').write_text('version: 6.11.0\n');before=_snapshot(P/'_bmad')
        said,w=self.init(P);self.assertIn("BMAD 6 files are still here (_bmad/_config/manifest.yaml): BMAD's own setup has not been run since the upgrade",said)
        self.assertEqual(_snapshot(P/'_bmad'),before)
        os.remove(P/'_bmad/_config/manifest.yaml');said,w=self.init(P);self.assertIn("checked by BMAD's resolver",said)
    def test_a_refusal_from_the_command_line_is_a_message_and_exit_3_not_a_crash(self):
        P=self.seven();self.team(P,'bmad-code-review','[[workflow.review_levels]]\ncode = "medium"\nprompt = "skim"\n')
        run=subprocess.run([sys.executable,str(SOURCE/'manage.py'),'init',str(P)],capture_output=True,text=True,env=self.child_env())
        self.assertEqual(run.returncode,3,run.stderr);self.assertNotIn('Traceback',run.stderr);self.assertIn("agentic-flow: ",run.stderr);self.assertIn("review level 'medium'",run.stderr)
    def test_documents(self):
        notice=(self.F/'NOTICE.md').read_text();self.assertIn('2047f07bc848a1f92fa28790237092cf3d260427',notice);self.assertIn('bmad-agent-dev.customize.toml',notice);self.assertIn('bmad-code-review.levels.customize.toml',notice)
        self.assertIn('review level',(SOURCE/'README.md').read_text());self.assertIn('\n155. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())


REAL_RUN=subprocess.run


class AfpProjectSetup(unittest.TestCase):
    """`afp project setup` drives BMAD's own install, update and upgrade (Story B2). setup/afp.py runs in this process with
    its settings in a temporary folder; every command it would run is recorded and played by a fake. A run is not attended
    unless a test says so with `attended`."""
    LOCK7={'version':2,'skills':{'bmad':{'source':'bmad-code-org/BMAD-METHOD'}}}
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0,str(SOURCE.parent/'scripts'))
        spec=importlib.util.spec_from_file_location('afp_for_setup_test',SOURCE.parent/'setup/afp.py');cls.afp=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.afp)
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.base=Path(tmp.name).resolve()
        self.repo=self.base/'repo';self.repo.mkdir();self.home=self.base/'home';self.home.mkdir();self.config=self.base/'config.json'
        self.calls=[];self.kws=[];self.asked=[];self.prompts=[];self.real_terminal=self.afp.terminal;self.knobs()
        for patch in (mock.patch.dict(os.environ,{'AGENTIC_FLOW_CONFIG':str(self.config)}),mock.patch.object(self.afp.af,'HOME',self.home),
                      mock.patch.object(self.afp,'INTERACTIVE',False),mock.patch.object(self.afp,'terminal',lambda:False),mock.patch.object(self.afp.subprocess,'run',self.fake),
                      mock.patch.object(self.afp.shutil,'which',lambda name:None)):
            patch.start();self.addCleanup(patch.stop)
    def knobs(self): self.node=0;self.installer=0;self.update=0;self.init=0;self.writes_lock=True;self.partial=False;self.update_drops_lock=False;self.update_damages_lock=False;self.generation=None
    def fresh(self):
        """An empty repository, default settings and nothing recorded, within one test."""
        shutil.rmtree(self.repo);self.repo.mkdir();self.config.unlink(missing_ok=True);self.calls.clear();self.kws.clear();self.asked.clear();self.prompts.clear();self.knobs()
    def make7(self): (self.repo/'skills-lock.json').write_text(json.dumps(self.LOCK7))
    def make6(self,kind='manifest'):
        if kind=='manifest': (self.repo/'_bmad/_config').mkdir(parents=True);(self.repo/'_bmad/_config/manifest.yaml').write_text('version: 6.11.0\n')
        elif kind=='folder': (self.repo/'_bmad/custom').mkdir(parents=True)   # a _bmad folder with no manifest
        else: (self.repo/{'agents':'.agents/skills/bmad-help','claude':'.claude/skills/bmad'}[kind]).mkdir(parents=True)
    @contextlib.contextmanager
    def attended(self,answers=None):
        """A person at a terminal: stdin and stdout are terminals. `answers` maps part of a question to the reply; Enter otherwise."""
        def answer(prompt=''):
            self.prompts.append(prompt);return next((reply for part,reply in (answers or {}).items() if part in prompt),'')
        with mock.patch.object(self.afp,'INTERACTIVE',True),mock.patch.object(self.afp,'terminal',lambda:True),mock.patch('builtins.input',side_effect=answer): yield
    def bmad_prompts(self): return [p for p in self.prompts if 'BMAD' in p]
    def npx(self): return [(cmd,Path(cwd) if cwd else cwd) for cmd,cwd in self.calls if cmd[0]=='npx']
    def order(self): return [o for o in (c[0] if c[0] in ('npx','node') else ('init' if 'init' in c else 'gen' if 'bmad-generation' in c else None) for c,_ in self.calls) if o]
    def fake(self,cmd,**kw):
        # A shell string is recorded whole, as one part.
        cmd=[cmd] if isinstance(cmd,(str,bytes)) else [str(part) for part in cmd];cmd=[part.decode() if isinstance(part,bytes) else part for part in cmd];self.calls.append((cmd,kw.get('cwd')));done=lambda rc=0,out='',err='':subprocess.CompletedProcess(cmd,rc,out,err)
        if cmd[0]=='git': return done(0,str(self.repo)+'\n' if 'rev-parse' in cmd else (' M .agents/skills/bmad-help/SKILL.md\n' if getattr(self,'dirty',False) and '--' in cmd else ''))
        if cmd[0]=='node': return done(self.node)
        if cmd[0]=='npx':
            self.kws.append(kw);update=cmd[3]=='update';code=self.update if update else self.installer
            if code==127: raise FileNotFoundError('npx')
            if not update and self.writes_lock and (self.partial or not code): (self.repo/'skills-lock.json').write_text(json.dumps(self.LOCK7))
            if update and self.update_drops_lock: (self.repo/'skills-lock.json').unlink()
            if update and self.update_damages_lock: (self.repo/'skills-lock.json').write_text('[]')
            return done(code)
        if 'bmad-generation' in cmd:
            self.asked.append(cmd)
            if self.generation is not None: return done(*self.generation)
            return REAL_RUN([sys.executable,str(SOURCE/'manage.py'),'bmad-generation',cmd[-1]],capture_output=True,text=True)
        if 'init' in cmd: return done(self.init)
        return done()
    real=staticmethod(subprocess.run)
    def setting(self,**bmad): self.config.write_text(json.dumps({'version':1,'bmad':bmad}))
    def setup(self,yes=True):
        out=io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
            rc=self.afp.cmd_project_setup(argparse_ns(path=str(self.repo),name='Demo',yes=yes,dev=None,space=None,bot=None),self.afp.af.load())
        return rc,out.getvalue()
    def ran(self,word): return [cmd for cmd,_ in self.calls if word in cmd]
    def recorded(self): return 'Demo' in ((self.afp.af.saved() or {}).get('projects') or {})
    def stopped(self,rc,out,installer=False,init=False):
        self.assertEqual(rc,1,out);self.assertIn('Demo was not recorded',out);self.assertFalse(self.recorded())
        self.assertEqual(bool(self.ran('npx')),installer,out);self.assertEqual(bool(self.ran('init')),init,out)
        self.assertFalse((self.repo/'.agentic').exists());self.assertNotIn('Recording the project',out)
    def test_generation_command_prints_6_or_7_or_exits_3_and_writes_nothing(self):
        import tomlkit,yaml;deps=self.base/'deps'   # its packages too, uncached, as in a project's own virtual environment
        for mod in (tomlkit,yaml): shutil.copytree(Path(mod.__file__).parent,deps/Path(mod.__file__).parent.name,ignore=shutil.ignore_patterns('__pycache__','*.so'))
        env={k:v for k,v in os.environ.items() if k not in ('PYTHONDONTWRITEBYTECODE','PYTHONPYCACHEPREFIX')};env['PYTHONPATH']=str(deps)
        def gen(): return self.real([sys.executable,str(checkout/'manage.py'),'bmad-generation',str(self.repo)],capture_output=True,text=True,cwd=self.base,env=env)
        # A copy of the workflow with no caches, run as afp runs it (no -B): the command itself must keep bytecode from being written.
        checkout=self.base/'wf';shutil.copytree(SOURCE,checkout,ignore=shutil.ignore_patterns('__pycache__','backups','node_modules','tests'))
        before=sorted(str(p) for p in self.base.rglob('*'));run=gen();self.assertEqual((run.returncode,run.stdout),(0,'6\n'))
        (self.repo/'skills-lock.json').write_text(json.dumps(self.LOCK7));run=gen();self.assertEqual((run.returncode,run.stdout,run.stderr),(0,'7\n',''))
        (self.repo/'skills-lock.json').write_text('{');run=gen();self.assertEqual((run.returncode,run.stdout),(3,''));self.assertIn('cannot be told',run.stderr);self.assertNotIn('Traceback',run.stderr)
        (self.repo/'skills-lock.json').unlink();self.assertEqual(sorted(str(p) for p in self.base.rglob('*')),before)
    def test_terminal_needs_both_stdin_and_stdout(self):
        for stdin,stdout,want in ((True,True,True),(True,False,False),(False,True,False),(False,False,False)):
            with mock.patch.object(self.afp.sys,'stdin',mock.Mock(isatty=lambda v=stdin:v)),mock.patch.object(self.afp.sys,'stdout',mock.Mock(isatty=lambda v=stdout:v)): self.assertIs(self.real_terminal(),want)
    # Rule 1: the package and the settings.
    def test_no_version_means_latest_and_installs_with_fixed_answers_when_not_attended(self):
        for bmad in (None,{'version':None},{'version':''},{'modules':['method']},{'modules':None}):
            self.fresh()
            if bmad is None: self.config.unlink(missing_ok=True)
            else: self.setting(**bmad)
            rc,out=self.setup();self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7','install','-d',str(self.repo),'-m','method','-t','claude-code,codex','-y'],self.repo)])
            self.assertTrue(self.ran('init'));self.assertTrue(self.recorded())
    def test_installs_pinned_then_runs_init_and_says_what_is_next(self):
        self.setting(version='7.2.1',modules=['method','tea']);rc,out=self.setup();self.assertEqual(rc,0,out)
        self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7.2.1','install','-d',str(self.repo),'-m','method,tea','-t','claude-code,codex','-y'],self.repo)])
        self.assertEqual(self.order(),['gen','node','npx','gen','init']);self.assertTrue(self.recorded())
        self.assertIn('bmad setup',out);self.assertIn('afp project setup',out);self.assertIn('mandatory review',out);self.assertNotIn('repository none',out)
        self.assertTrue(all(str(SOURCE/'manage.py') in c for c in self.asked))
        self.assertFalse([k for kw in self.kws for k in kw if k in ('capture_output','stdout','stderr','stdin','input')])   # BMAD's output goes to the terminal, uncaptured
    def test_default_modules_and_the_setting_survives_a_save(self):
        af=self.afp.af;self.assertEqual(af.DEFAULTS['bmad'],{'version':None,'modules':['method']})
        cfg=af.load();self.afp.setkey(cfg,'bmad.version','"7.2.1"');af.save(cfg);self.assertEqual(af.load()['bmad'],{'version':'7.2.1','modules':['method']})
        self.assertEqual(json.loads(self.config.read_text())['version'],1)
        rc,out=self.setup();self.assertEqual(rc,0,out);cmd=self.ran('npx')[0];self.assertEqual(cmd[cmd.index('-m')+1],'method');self.assertEqual(cmd[2],'bmad-method@7.2.1');self.assertEqual(af.load()['bmad']['version'],'7.2.1')   # recording the project keeps it
        cfg=af.load();self.afp.setkey(cfg,'bmad.version','null');af.save(cfg);self.assertIsNone(af.load()['bmad']['version']);self.assertNotIn('bmad',json.loads(self.config.read_text()))
    def test_a_setting_that_cannot_be_used_stops_before_anything_runs(self):
        for bmad in ({'version':'latest'},{'version':'7'},{'version':'6.11.0'},{'version':7.2},{'version':'7.2.1 && x'},{'version':'7.2.1\n'},{'version':'07.2.1'},{'version':True},{'version':False},{'version':0},{'version':'7.2\u0661.1'},{'version':'7.\u0662.1'},
                     {'version':'7.2.1','modules':'method'},{'version':'7.2.1','modules':[]},{'version':'7.2.1','modules':['method','Bad']},{'version':'7.2.1','modules':['a;b']},
                     {'version':'7.2.1','modules':['method','method']},{'version':'7.2.1','modules':[1]},{'version':'7.2.1','modules':['-t']},
                     {'modules':'method'},{'modules':[]},{'modules':['Bad']},{'version':None,'modules':['-y']},{'version':'','modules':[1]}):   # the modules are checked with no version too
            self.fresh();self.setting(**bmad);rc,out=self.setup();self.stopped(rc,out);self.assertFalse(self.asked,bmad);self.assertFalse(self.ran('node'),bmad);self.assertIn('bmad.',out);self.assertNotIn('clear',out);self.assertIn('latest',out)
        self.fresh();self.config.write_text(json.dumps({'version':1,'bmad':'7.2.1'}));rc,out=self.setup();self.stopped(rc,out)
        for bmad in ({'modules':['Bad']},{'version':'7'}):   # attended, and beside BMAD 7 or 6 as well: a setting is checked before anything is looked at
            for make in (lambda:None,self.make7,self.make6):
                self.fresh();self.setting(**bmad);make()
                with self.attended(): rc,out=self.setup(yes=False)
                self.stopped(rc,out);self.assertFalse(self.asked);self.assertFalse(self.bmad_prompts())
    def test_modules_are_not_passed_when_attended(self):
        self.setting(version='7.3.0',modules=['method','tea'])
        with self.attended(): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7.3.0','install','-d',str(self.repo)],self.repo)])
    # Rule 2: attended.
    def test_yes_or_a_stdout_that_is_no_terminal_is_not_attended(self):
        want=[(['npx','-y','bmad-method@7','install','-d',str(self.repo),'-m','method','-t','claude-code,codex','-y'],self.repo)]
        with self.attended(): rc,out=self.setup(yes=True)   # --yes at a terminal
        self.assertEqual(rc,0,out);self.assertEqual(self.npx(),want);self.assertFalse(self.prompts)
        self.fresh()
        with self.attended(),mock.patch.object(self.afp,'terminal',lambda:False): rc,out=self.setup(yes=False)   # stdin a terminal, stdout piped
        self.assertEqual(rc,0,out);self.assertEqual(self.npx(),want);self.assertFalse(self.bmad_prompts())
        self.fresh();self.make6()
        with self.attended({'Upgrade':'y'}),mock.patch.object(self.afp,'terminal',lambda:False): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertFalse(self.bmad_prompts())
        self.fresh();self.make7()
        with self.attended({'Update BMAD':'n'}),mock.patch.object(self.afp,'terminal',lambda:False): rc,out=self.setup(yes=False)   # not asked: the default, yes
        self.assertEqual(rc,0,out);self.assertEqual(len(self.npx()),1);self.assertFalse(self.bmad_prompts())
    # Rule 4: nothing there.
    def test_attended_install_hands_the_terminal_to_bmad_and_runs_init_without_a_second_question(self):
        with self.attended({"workflow's init":'n'}): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7','install','-d',str(self.repo)],self.repo)])
        self.assertEqual(self.order(),['gen','node','npx','gen','init']);self.assertTrue(self.recorded());self.assertIn('bmad setup',out);self.assertIn('afp project setup',out);self.assertIn('mandatory review',out)
        (prompt,)=self.bmad_prompts();self.assertIn('Install BMAD',prompt);self.assertIn('[Y/n]',prompt);self.assertFalse([p for p in self.prompts if "workflow's init" in p])
        self.assertFalse([k for kw in self.kws for k in kw if k in ('capture_output','stdout','stderr','stdin','input')])
    def test_declining_the_install_runs_no_tool_and_goes_on_to_init_on_the_baseline(self):
        self.setting(version='7.2.1');self.node=1   # Node is not looked at when no tool of BMAD's would run
        with self.attended({'Install BMAD':'n'}): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertFalse(self.ran('node'));self.assertTrue(self.ran('init'));self.assertTrue(self.recorded());self.assertIn('BMAD 6 baseline',out);self.assertNotIn('bmad setup',out)
        self.assertTrue([p for p in self.prompts if "workflow's init" in p])
    # Rule 5: BMAD 7 there.
    def test_bmad_7_there_is_updated_not_installed_even_beside_a_manifest(self):
        for bmad,package in (({},'bmad-method@7'),({'version':'7.2.1','modules':['method','tea']},'bmad-method@7.2.1')):
            self.fresh();self.setting(**bmad);self.make7();self.make6()
            rc,out=self.setup();self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y',package,'update','-d',str(self.repo)],self.repo)])
            self.assertEqual(self.order(),['gen','node','npx','gen','init']);self.assertTrue(self.recorded());self.assertIn('BMAD updated',out)
            self.assertIn('review is NOT configured',out);self.assertIn('bmad setup',out)   # BMAD's setup has not run in this repository
            (self.repo/'_bmad/scripts').mkdir(parents=True,exist_ok=True);(self.repo/'_bmad/scripts/resolve_customization.py').write_text('')
            rc,out=self.setup();self.assertEqual(rc,0,out);self.assertNotIn('review is NOT configured',out);self.assertNotIn('bmad setup',out)
        self.fresh();self.make7()
        with self.attended(): rc,out=self.setup(yes=False)   # Enter takes the default, yes
        self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7','update','-d',str(self.repo)],self.repo)])
        (prompt,)=self.bmad_prompts();self.assertIn('Update BMAD',prompt);self.assertIn('[Y/n]',prompt);self.assertFalse([p for p in self.prompts if "workflow's init" in p]);self.assertTrue(self.ran('init'))   # init is not a question on BMAD 7
    def test_uncommitted_bmad_files_stop_an_unattended_update_and_are_a_question_attended(self):
        self.make7();self.dirty=True
        rc,out=self.setup();self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertIn('uncommitted changes',out);self.assertIn('BMAD not updated',out);self.assertTrue(self.ran('init'));self.assertTrue(self.recorded())
        self.fresh();self.make7()
        with self.attended(): rc,out=self.setup(yes=False)      # Enter: update yes, then "update anyway?" default no
        self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertTrue([p for p in self.prompts if 'Update anyway' in p and '[y/N]' in p])
        self.fresh();self.make7()
        with self.attended({'Update anyway':'y'}): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertEqual(len(self.npx()),1);self.assertIn('BMAD updated',out)
    def test_with_no_pin_set_up_stays_inside_the_bmad_generation_it_knows(self):
        self.assertEqual(self.afp.BMAD_KNOWN,7);self.make7();rc,out=self.setup();self.assertEqual(self.npx()[0][0][2],'bmad-method@7')
    def test_declining_the_update_runs_nothing(self):
        self.setting(version='7.2.1');self.make7();self.node=1
        with self.attended({'Update BMAD':'n'}): rc,out=self.setup(yes=False)
        self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertFalse(self.ran('node'));self.assertEqual(len(self.asked),1);self.assertTrue(self.ran('init'));self.assertTrue(self.recorded());self.assertNotIn('BMAD updated',out)
    def test_a_failed_update_is_a_warning_and_set_up_goes_on(self):
        for code in (1,127):
            self.fresh();self.make7();self.update=code;rc,out=self.setup();self.assertEqual(rc,0,out);self.assertTrue(self.npx());self.assertEqual(self.order(),['gen','node','npx','gen','init'])
            self.assertIn('warn',out);self.assertIn('update failed' if code==1 else 'could not be started',out);self.assertIn('is still BMAD 7',out);self.assertNotIn('BMAD updated',out);self.assertTrue(self.recorded())
    def test_an_update_that_leaves_no_bmad_7_stops(self):
        for code in (0,1):
            self.fresh();self.make7();self.update=code;self.update_drops_lock=True;rc,out=self.setup();self.stopped(rc,out,installer=True);self.assertIn('no longer a BMAD 7 install',out)
        self.fresh();self.make7();self.update_damages_lock=True;rc,out=self.setup();self.stopped(rc,out,installer=True);self.assertIn('cannot be told',out)
    # Rule 6: BMAD 6 there.
    def test_a_bmad_6_repository_is_never_upgraded_when_not_attended(self):
        self.setting(version='7.2.1');self.node=1   # Node is not looked at for a repository no tool runs in
        for kind in ('manifest','agents','claude','folder'):
            self.fresh();self.make6(kind)
            rc,out=self.setup();self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertFalse(self.ran('node'));self.assertTrue(self.ran('init'));self.assertIn('has BMAD 6',out);self.assertIn('left on BMAD 6',out);self.assertTrue(self.recorded())
        self.fresh();(self.repo/'.agents/skills/other').mkdir(parents=True);self.node=0;rc,out=self.setup();self.assertTrue(self.npx(),out);self.assertNotIn('has BMAD 6',out)
    def test_the_upgrade_is_offered_with_no_as_the_default(self):
        for answer in ('','n'):
            self.fresh();self.make6();self.node=1
            with self.attended({'Upgrade':answer}): rc,out=self.setup(yes=False)
            self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertFalse(self.ran('node'));self.assertTrue(self.ran('init'));self.assertTrue(self.recorded());self.assertIn('has BMAD 6',out);self.assertIn('stays on BMAD 6',out)
            (prompt,)=self.bmad_prompts();self.assertIn('Upgrade to BMAD 7',prompt);self.assertIn('[y/N]',prompt)
    def test_accepting_the_upgrade_runs_the_installer_attended_then_init(self):
        for kind in ('manifest','agents','claude','folder'):
            self.fresh();self.setting(modules=['method','tea']);self.make6(kind)
            with self.attended({'Upgrade':'y',"workflow's init":'n'}): rc,out=self.setup(yes=False)
            self.assertEqual(rc,0,out);self.assertEqual(self.npx(),[(['npx','-y','bmad-method@7','install','-d',str(self.repo)],self.repo)]);self.assertEqual(self.order(),['gen','node','npx','gen','init'])
            self.assertTrue(self.recorded());self.assertIn('bmad setup',out);self.assertIn('mandatory review',out);self.assertFalse([p for p in self.prompts if "workflow's init" in p])
    def test_an_upgrade_bmad_ends_non_zero_is_not_upgraded_and_stops(self):
        for code in (1,127):   # 1 is also what BMAD exits with when the person declines at its own question
            self.fresh();self.make6();self.installer=code
            with self.attended({'Upgrade':'y'}): rc,out=self.setup(yes=False)
            self.stopped(rc,out,installer=True);self.assertIn('not upgraded',out)
        self.fresh();self.make6();self.writes_lock=False
        with self.attended({'Upgrade':'y'}): rc,out=self.setup(yes=False)
        self.stopped(rc,out,installer=True);self.assertIn('not a BMAD 7 install',out)
    def test_a_skills_folder_that_cannot_be_listed_stops_before_installing(self):
        (self.repo/'.agents').mkdir();(self.repo/'.agents/skills').write_text('not a folder')   # listing it fails, and not with "missing"
        rc,out=self.setup();self.stopped(rc,out);self.assertIn('cannot tell',out);self.assertFalse(self.ran('node'))
        real=os.listdir
        def denied(path): 
            if str(path).endswith('.claude/skills'): raise PermissionError(13,'Permission denied',str(path))
            return real(path)
        (self.repo/'.agents/skills').unlink();self.calls.clear()
        with mock.patch.object(self.afp.os,'listdir',denied): rc,out=self.setup()
        self.stopped(rc,out);self.assertIn('cannot tell',out)
    # Rule 8: Node, looked at only just before one of BMAD's tools would run.
    def test_old_or_missing_node_stops_when_a_version_is_pinned(self):
        for make,answers in ((lambda:None,None),(self.make7,None),(self.make6,{'Upgrade':'y'})):
            for code in (1,127):
                self.fresh();self.setting(version='7.2.1');make();self.node=code
                if answers is None: rc,out=self.setup()
                else:
                    with self.attended(answers): rc,out=self.setup(yes=False)
                self.stopped(rc,out);self.assertIn('Node.js 22',out);self.assertTrue(self.ran('node'))
    def test_old_or_missing_node_with_no_pin_runs_no_tool_and_goes_on(self):
        for make,answers,said in ((lambda:None,None,'BMAD 6 baseline'),(self.make7,None,'not updated'),(self.make6,{'Upgrade':'y'},'stays on BMAD 6')):
            for code in (1,127):
                self.fresh();make();self.node=code
                if answers is None: rc,out=self.setup()
                else:
                    with self.attended(answers): rc,out=self.setup(yes=False)
                self.assertEqual(rc,0,out);self.assertFalse(self.npx());self.assertTrue(self.ran('node'));self.assertTrue(self.ran('init'));self.assertTrue(self.recorded());self.assertIn('Node.js 22',out);self.assertIn(said,out);self.assertNotIn('BMAD 7 installed',out)
    # Rule 9: failures stop set-up.
    def test_a_workflow_that_does_not_know_bmad_7_stops_and_names_the_fix(self):
        for bmad in ({},{'version':'7.2.1'}):
            for answer in ((2,'','usage: manage.py'),(0,'',''),(0,'8\n',''),(1,'7\n',''),(127,'','not found')):
                self.fresh();self.setting(**bmad);self.generation=answer;rc,out=self.setup();self.stopped(rc,out);self.assertIn(str(SOURCE),out);self.assertIn('afp update',out);self.assertNotIn('clear the setting',out);self.assertFalse(self.ran('node'))
        self.assertEqual({kind:self.afp.workflow_fix(kind).split()[0] for kind in ('built-in','earlier','settings')},{'built-in':'run','earlier':'run','settings':'point'});self.assertIn('workflow switch',self.afp.workflow_fix('earlier'))
    def test_a_damaged_lock_stops_with_the_workflows_reason(self):
        for bmad in ({},{'version':'7.2.1'}):
            self.fresh();self.setting(**bmad);(self.repo/'skills-lock.json').write_text('[]');rc,out=self.setup();self.stopped(rc,out);self.assertIn('cannot be told',out)
    def test_installer_failure_stops_before_init(self):
        for bmad in ({},{'version':'7.2.1'}):
            for code in (1,127): self.fresh();self.setting(**bmad);self.installer=code;rc,out=self.setup();self.stopped(rc,out,installer=True);self.assertIn('installer',out)
        self.fresh();self.installer=1;self.partial=True;rc,out=self.setup();self.stopped(rc,out,installer=True);self.assertIn('git status',out)   # a failed installer that got as far as the lock
        self.fresh();self.installer=1
        with self.attended(): rc,out=self.setup(yes=False)
        self.stopped(rc,out,installer=True)
    def test_zero_exit_without_a_bmad_7_lock_stops_before_init(self):
        self.writes_lock=False;rc,out=self.setup();self.stopped(rc,out,installer=True);self.assertIn('not a BMAD 7 install',out)
    def test_failed_init_stops_and_records_nothing(self):
        self.init=3;rc,out=self.setup();self.stopped(rc,out,installer=True,init=True)   # after an install
        self.fresh();self.make6();self.init=3;rc,out=self.setup();self.stopped(rc,out,init=True)   # on BMAD 6
        self.fresh();self.make7();self.update=1;self.init=3;rc,out=self.setup();self.stopped(rc,out,installer=True,init=True)   # after a failed update
    def test_a_failure_leaves_an_earlier_record_as_it_was(self):
        self.config.write_text(json.dumps({'version':1,'projects':{'Demo':{'repo':str(self.repo),'bot':'kept'}}}));before=self.config.read_text()
        self.installer=1;rc,out=self.setup();self.assertEqual(rc,1);self.assertEqual(self.config.read_text(),before)
    def test_documents(self):
        readme=(SOURCE.parent/'README.md').read_text()
        for text in ('bmad.version','bmad.modules','bmad setup','not recorded','bmad-method@7','Upgrade to BMAD 7','Node 22','not the skills'): self.assertIn(text,readme)
        self.assertNotIn('when this machine asks for it',readme)
        decisions=(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text()
        self.assertIn('bmad-generation',(SOURCE/'README.md').read_text());self.assertIn('\n151. ',decisions);self.assertIn('\n156. ',decisions)
        self.assertIn('bmad-method@7',(SOURCE.parent/'CHANGELOG.md').read_text())

    def test_update_install_and_project_setup_run_no_machine_command(self):
        # Retiring or restoring the machine-wide skill links is only ever a person's explicit command (Story 0c, M7).
        def boom(*a,**k): raise OSError('no network in a test')
        away={'HOME':str(self.home),'ORCA_USER_DATA_PATH':str(self.base/'orca-data'),'XDG_CONFIG_HOME':str(self.base/'xdg'),'APPDATA':str(self.base/'appdata')}   # every folder afp can be pointed at stays in the temporary one
        with mock.patch.dict(os.environ,away),mock.patch.object(self.afp.urllib.request,'urlopen',boom),mock.patch.object(self.afp.shutil,'which',lambda name:f'/usr/bin/{name}'):
            out=io.StringIO()
            with mock.patch.object(self.afp.subprocess,'Popen',boom),mock.patch.object(self.afp.subprocess,'check_output',boom),contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
                rc=self.afp.cmd_update(argparse_ns(cmd='update'))
            self.assertEqual(rc,0,out.getvalue());update=list(self.calls);self.calls.clear()
            self.setting(version='7.2.1');rc,said=self.setup();self.assertEqual(rc,0,said)
        self.assertTrue([c for c,_ in update if c[-1]=='globals' and c[-2].endswith('manage.py')],update)   # the run did reach the workflow's machine set-up
        self.assertTrue(self.ran('init'))
        for cmd,_ in update+self.calls: self.assertFalse([part for part in cmd if 'machine' in part.lower()],cmd)
        self.calls.clear();self.fake('agentic-flow skills machine retire',shell=True);self.assertTrue([part for cmd,_ in self.calls for part in cmd if 'machine' in part])   # the recorder would show a shell string too


def argparse_ns(**kw):
    import argparse
    return argparse.Namespace(**kw)


if __name__=='__main__':unittest.main()
