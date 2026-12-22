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
        (m.HOME/'.codex/config.toml').write_text('model="old"\nnotify=["keep"]\n[plugins.example]\nenabled=true\n')
        (m.HOME/'.claude').mkdir()
        (m.HOME/'.claude/settings.json').write_text('{"model":"my-claude","voiceEnabled":true}')
        m.globals_setup(m.Writer())
        d=tomllib.loads((m.HOME/'.codex/config.toml').read_text())
        self.assertEqual(d['notify'],['keep']);self.assertTrue(d['plugins']['example']['enabled'])
        self.assertEqual(d['model_reasoning_effort'],'high')
        self.assertEqual(json.loads((m.HOME/'.claude/settings.json').read_text())['model'],'my-claude')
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
        found=subprocess.run(['git','grep','-l','-I','-F',home],cwd=SOURCE,capture_output=True,text=True).stdout.split()
        self.assertEqual(found,[])

if __name__=='__main__':unittest.main()
