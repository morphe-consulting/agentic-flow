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

# ---- Story 0d1: `skills check` (read-only) and `init` in a project that owns its BMAD skills ----
import contextlib
import hashlib
import io
import stat
import sys
from unittest import mock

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
    def own(self,*flags,project=None,expect=None,given=None,writes=None,changes=None,record=True):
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
            if was is None and now==('dir',0o755) and rel in ('.agents','.agents/skills','.claude','.claude/skills'): continue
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
    def test_real_skills_in_agents_get_their_pair_in_claude(self):
        P=self.project;self.real(self.A,'bmad-a');self.real(self.A,'tool');self.link(self.C,'bmad-a',str(m.ROOT/'skills/bmad-a'))
        self.own(expect=0,changes={f'{self.C}/bmad-a':(str(m.ROOT/'skills/bmad-a'),'../../.agents/skills/bmad-a'),f'{self.C}/tool':(None,'../../.agents/skills/tool')})
        self.assertEqual(self.links()[self.C],{'bmad-a':'../../.agents/skills/bmad-a','tool':'../../.agents/skills/tool'})
        self.assertIn(f'add {self.C} {self.A}, commit',self.output)                              # no _bmad here, so it is not named
    def test_bmad_7_layout_needs_nothing_and_leaves_no_backup(self):
        self.healthy(repo=False);before=self.links()
        self.own(expect=0,writes=False);self.assertEqual(self.links(),before);self.assertEqual(self.manifests(),[])
        self.assertFalse(os.path.lexists(m.ROOT/'backups'));self.assertIn('nothing to change',self.output)
    def test_a_project_without_its_own_bmad_skills_is_left_as_it_is(self):
        P=self.project;self.real(self.C,'deploy');self.link(self.A,'deploy',str(P/self.C/'deploy'))
        for folder in m.SKILL_FOLDERS: self.link(folder,'bmad-a',str(m.ROOT/'skills/bmad-a'))
        before=self.links()
        for flags in ((),('--drop-workflow-links',),('--dry-run',)):
            self.own(*flags,expect=1,writes=False);self.assertEqual(self.links(),before)
            self.assertIn('has no BMAD skills of its own',self.output);self.assertIn('not available yet',self.output)
        self.assertEqual(self.manifests(),[])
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
        Q=self.base/'plain';Q.mkdir();self.real(self.C,'deploy',Q);self.own(project=Q,expect=1,writes=False);self.own('--drop-workflow-links',project=Q,expect=1,writes=False)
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
        (P/m.OWN_MARKER).write_text('[]');refused(say='interrupted copy');refused('--dry-run');os.remove(P/m.OWN_MARKER)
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
        run=self.command(str(SOURCE.parent/'setup/afp.py'),'workflow','skills','own',str(empty),project=empty);self.assertEqual(run.returncode,1)
        self.assertIn('skills own PROJECT',subprocess.run([sys.executable,str(SOURCE.parent/'setup/afp.py'),'workflow'],capture_output=True,text=True,env=self.child_env()).stdout)
    def test_documents_describe_the_command(self):
        flat=lambda path:' '.join(path.read_text().split())
        for text in (flat(SOURCE/'README.md'),flat(SOURCE.parent/'README.md')):
            self.assertIn('skills own',text);self.assertIn('--dry-run',text);self.assertIn('--drop-workflow-links',text)
            self.assertNotIn('planned `skills own`',text)
        self.assertIn('\n146. ',(SOURCE.parent/'DECISIONS-2026-12-16.md').read_text())


if __name__=='__main__':unittest.main()
