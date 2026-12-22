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
    def _bmad7(self):
        # What BMAD 7's installer leaves: its skills, pinned by skills-lock.json, and no _bmad scaffold.
        (self.project/'skills-lock.json').write_text(json.dumps({'version':2,'skills':{'bmad':{
            'source':'bmad-code-org/BMAD-METHOD','commit':'0'*40,'skillPath':'skills/core-tools/bmad/SKILL.md'}}}))
        own=self.project/'.agents/skills/bmad-build';own.mkdir(parents=True);(own/'SKILL.md').write_text('seven')
        (m.ROOT/'skills/bmad-build').mkdir();(m.ROOT/'skills/bmad-build/SKILL.md').write_text('six')
    BUILTIN={'quick_lenses':['quick'],'thorough_lenses':['blind-hunter','edge-case-hunter','verification-gap','intent-alignment']}
    def _lenses(self,name):
        d=tomllib.loads((self.project/'_bmad/custom'/name).read_text())['workflow']
        return {k:{x['id']:x for x in d.get(k,[])} for k in self.BUILTIN},d
    def _assert_gate(self,name):
        sets,d=self._lenses(name)
        for k in self.BUILTIN:
            for lens in [x for v in self.BUILTIN.values() for x in v]:
                self.assertEqual(sets[k][lens],{'id':lens,'instruction':''},(name,k,lens))
            gate=sets[k]['executable-codex-qa']
            self.assertIn('agentic-flow qa',gate['instruction']);self.assertFalse(gate.get('when'))
            self.assertEqual(list(sets[k])[-1],'executable-codex-qa')
        self.assertNotEqual(d.get('review'),'none')
        return sets,d
    def test_bmad7_project_keeps_its_own_skills_and_gets_the_review_in_both_lens_sets(self):
        self._bmad7()
        self.assertEqual(m.bmad_major(self.project),7)
        m.init(self.project,m.Writer())
        self.assertFalse((self.project/'_bmad/config.toml').exists())          # no BMAD 6 scaffold
        self.assertEqual((self.project/'.agents/skills/bmad-build/SKILL.md').read_text(),'seven')
        self.assertFalse((self.project/'.claude/skills/bmad-build').exists())  # the BMAD 6 copy is not linked
        self.assertTrue((self.project/'.claude/skills/example').is_symlink())  # this workflow's own skill is
        for skill in ['bmad-build-auto.toml','bmad-code-review.toml']:
            sets,d=self._assert_gate(skill)
            self.assertNotIn('review_layers',d)
        self.assertIn('BMAD 7',json.loads((self.project/'.agentic-flow.json').read_text())['baseline'])
        second=m.Writer();m.init(self.project,second);self.assertEqual(second.changes,[])
    def test_bmad7_review_none_or_a_disabled_lens_cannot_remove_the_review(self):
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        off=('[workflow]\nreview="none"\non_complete="keep"\n[[workflow.quick_lenses]]\nid="executable-codex-qa"\ninstruction=""\nwhen="false"\n'
             '[[workflow.thorough_lenses]]\nid="team-lens"\ninstruction="team recipe"\n[workflow.extra]\nkey="v"\n')
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:(root/name).write_text(off)
        m.customize(self.project,'bmad-build-auto',m.Writer())
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
            sets,d=self._assert_gate(name)
            self.assertEqual(d['review'],'quick');self.assertEqual(d['on_complete'],'keep');self.assertEqual(d['extra'],{'key':'v'})
            self.assertEqual(sets['thorough_lenses']['team-lens']['instruction'],'team recipe')
        second=m.Writer();m.customize(self.project,'bmad-build-auto',second);self.assertEqual(second.changes,[])
    def test_bmad7_empty_and_inline_lens_arrays_stay_valid_toml(self):
        # Review finding: tables appended to `quick_lenses = []` or to an inline array do not parse.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        cases={'empty':'[workflow]\nquick_lenses = []\nthorough_lenses = []\n',
               'inline':'[workflow]\nquick_lenses = [{id="team",instruction="keep"}]\nthorough_lenses = [{id="quick",instruction="x"}, {id="mine",instruction="also keep",when="ci"}]\n',
               'inline table':'workflow = {quick_lenses = [{id="team",instruction="keep"}]}\n'}
        for label,text in cases.items():
            for layer in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
                for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:(root/name).unlink(missing_ok=True)
                (root/layer).write_text(text)
                m.customize(self.project,'bmad-build-auto',m.Writer())
                for name in ['bmad-build-auto.toml']+([layer] if layer.endswith('.user.toml') else []):
                    sets,d=self._assert_gate(name)
                if label!='empty':
                    kept,_=self._lenses(layer)
                    self.assertEqual(kept['quick_lenses']['team']['instruction'],'keep',(label,layer))
                if label=='inline':
                    self.assertEqual(kept['thorough_lenses']['mine'],{'id':'mine','instruction':'also keep','when':'ci'})
                second=m.Writer();m.customize(self.project,'bmad-build-auto',second);self.assertEqual(second.changes,[],(label,layer))
    def test_bmad7_built_in_lenses_cannot_be_switched_back_on(self):
        # Review finding: a layer that supplies a built-in lens id with an instruction kept it active.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        on=('[workflow]\n[[workflow.quick_lenses]]\nid="quick"\ninstruction="run the quick lens"\n'
            '[[workflow.thorough_lenses]]\nid="blind-hunter"\nname="Blind"\ninstruction="hunt"\n'
            '[[workflow.thorough_lenses]]\nid="team-lens"\ninstruction="team recipe"\n'
            '[[workflow.thorough_lenses]]\nid="intent-alignment"\ninstruction="align"\nwhen="always"\n')
        for layers in (['bmad-code-review.toml'],['bmad-code-review.user.toml'],['bmad-code-review.toml','bmad-code-review.user.toml']):
            for name in ['bmad-code-review.toml','bmad-code-review.user.toml']:(root/name).unlink(missing_ok=True)
            for name in layers:(root/name).write_text(on)
            m.customize(self.project,'bmad-code-review',m.Writer())
            for name in set(layers)|{'bmad-code-review.toml'}:
                sets,d=self._assert_gate(name)
            for name in layers:
                sets,_=self._lenses(name)
                self.assertEqual(sets['thorough_lenses']['team-lens']['instruction'],'team recipe')
                self.assertNotIn('when',sets['thorough_lenses']['intent-alignment'])
            second=m.Writer();m.customize(self.project,'bmad-code-review',second);self.assertEqual(second.changes,[],layers)
    def test_bmad7_a_built_in_lens_named_in_the_other_set_is_switched_off_too(self):
        # Second review: blind-hunter in quick_lenses, or quick in thorough_lenses, stayed active.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        cross=('[[workflow.quick_lenses]]\nid="blind-hunter"\ninstruction="hunt"\n'
               '[[workflow.thorough_lenses]]\nid="quick"\ninstruction="run"\n')
        for layers in (['bmad-build-auto.toml'],['bmad-build-auto.user.toml']):
            for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:(root/name).unlink(missing_ok=True)
            for name in layers:(root/name).write_text(cross)
            m.customize(self.project,'bmad-build-auto',m.Writer())
            for name in set(layers)|{'bmad-build-auto.toml'}:self._assert_gate(name)
            second=m.Writer();m.customize(self.project,'bmad-build-auto',second);self.assertEqual(second.changes,[])
    def test_bmad7_a_file_with_no_final_newline_keeps_its_lens(self):
        # Second review: the appended tables ran into the last line.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
            (root/name).write_text('[[workflow.quick_lenses]]\nid="team"\ninstruction="keep"')
        m.customize(self.project,'bmad-build-auto',m.Writer())
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
            sets,_=self._assert_gate(name);self.assertEqual(sets['quick_lenses']['team']['instruction'],'keep')
        second=m.Writer();m.customize(self.project,'bmad-build-auto',second);self.assertEqual(second.changes,[])
    def test_bmad7_a_review_set_split_around_another_table_still_gets_the_review(self):
        # Second review: an in-place edit did not reach a list written in two places.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        split=('# team notes\n[[workflow.quick_lenses]]\nid="team"\ninstruction="keep"\n[other]\nk=1\n'
               '[[workflow.quick_lenses]]\nid="quick"\ninstruction="run"\n')
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:(root/name).write_text(split)
        m.customize(self.project,'bmad-build-auto',m.Writer())
        for name in ['bmad-build-auto.toml','bmad-build-auto.user.toml']:
            sets,_=self._assert_gate(name);self.assertEqual(sets['quick_lenses']['team']['instruction'],'keep')
            self.assertEqual(tomllib.loads((root/name).read_text())['other'],{'k':1})
        second=m.Writer();m.customize(self.project,'bmad-build-auto',second);self.assertEqual(second.changes,[])
    def test_bmad7_nothing_is_written_unless_both_layers_come_out_right(self):
        # Second review: the team file was saved before the check failed. Both layers are worked out first.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        team='[workflow]\non_complete="keep"\n';(root/'bmad-build-auto.toml').write_text(team)
        for bad in ['[workflow]\nthorough_lenses = "all"\n','workflow = 3\n','[workflow]\nquick_lenses = [1,2]\n','[workflow\n']:
            (root/'bmad-build-auto.user.toml').write_text(bad)
            writer=m.Writer()
            with self.assertRaises(Exception):m.customize(self.project,'bmad-build-auto',writer)
            self.assertEqual(writer.changes,[],bad)
            self.assertEqual((root/'bmad-build-auto.toml').read_text(),team)
            self.assertEqual((root/'bmad-build-auto.user.toml').read_text(),bad)
    def test_bmad7_ordinary_files_keep_their_comments_and_other_settings(self):
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        text=('# why we keep this\n[workflow]\non_complete = "notify the channel"  # team rule\n\n'
              '[[workflow.thorough_lenses]]\n# our security pass\nid = "security"\ninstruction = """\nline one\nline two\n"""\n')
        (root/'bmad-code-review.toml').write_text(text)
        m.customize(self.project,'bmad-code-review',m.Writer())
        out=(root/'bmad-code-review.toml').read_text()
        self.assertIn('# why we keep this',out);self.assertIn('# team rule',out)
        sets,d=self._assert_gate('bmad-code-review.toml')
        self.assertEqual(d['on_complete'],'notify the channel')
        self.assertEqual(sets['thorough_lenses']['security']['instruction'],'line one\nline two\n')
    def test_bmad7_every_way_of_writing_a_layer_ends_with_the_review_effective(self):
        # Each review set written in each form TOML allows, in the team layer, the personal layer or both,
        # with and without a final newline. Whatever the form: the review is on, every built-in lens is
        # off, the layer's own lens and other settings survive, and a second run changes nothing.
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        def forms(name):
            own='{id="own-%s",instruction="keep"}'%name
            return {'absent':('',''),
                    'empty':('%s = []\n'%name,''),
                    'inline':('%s = [%s, {id="quick",instruction="on"}, {id="blind-hunter",instruction="on"}]\n'%(name,own),''),
                    'tables':('','[[workflow.%s]]\nid="own-%s"\ninstruction="keep"\n[[workflow.%s]]\nid="intent-alignment"\ninstruction="on"\nwhen="x"\n'%(name,name,name)),
                    'split':('','[[workflow.%s]]\nid="own-%s"\ninstruction="keep"\n[other_%s]\nk=1\n[[workflow.%s]]\nid="executable-codex-qa"\ninstruction=""\n'%(name,name,name,name))}
        count=0
        for qform,(qkey,qtab) in forms('quick_lenses').items():
            for tform,(tkey,ttab) in forms('thorough_lenses').items():
                for review in ('','review = "none"\n','review = "thorough"\n'):
                    for ending in ('\n',''):
                        text=('[workflow]\non_complete = "keep"\n'+review+qkey+tkey+qtab+ttab).rstrip('\n')+ending
                        expected=tomllib.loads(text)
                        for layers in (['t'],['u'],['t','u']):
                            files={'t':root/'bmad-build-auto.toml','u':root/'bmad-build-auto.user.toml'}
                            for f in files.values():f.unlink(missing_ok=True)
                            for layer in layers:files[layer].write_text(text)
                            case=(qform,tform,review.strip(),repr(ending),layers)
                            m.customize(self.project,'bmad-build-auto',m.Writer())
                            for layer in set(layers)|{'t'}:self._assert_gate(files[layer].name)
                            for layer in layers:
                                got=tomllib.loads(files[layer].read_text())
                                self.assertEqual(got['workflow']['on_complete'],'keep',case)
                                self.assertEqual({k:v for k,v in got.items() if k!='workflow'},{k:v for k,v in expected.items() if k!='workflow'},case)
                                for name,form in (('quick_lenses',qform),('thorough_lenses',tform)):
                                    ids=[x['id'] for x in got['workflow'][name]]
                                    self.assertEqual('own-'+name in ids,form in ('inline','tables','split'),case)
                                    self.assertEqual(len(ids),len(set(ids)),case)
                            second=m.Writer();m.customize(self.project,'bmad-build-auto',second)
                            self.assertEqual(second.changes,[],case);count+=1
        self.assertEqual(count,5*5*3*2*3)
    def test_bmad7_a_lens_list_of_the_wrong_shape_stops_instead_of_writing(self):
        self._bmad7()
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        (root/'bmad-build-auto.toml').write_text('[workflow]\nquick_lenses = "all"\n')
        with self.assertRaises(ValueError):m.customize(self.project,'bmad-build-auto',m.Writer())
        self.assertEqual((root/'bmad-build-auto.toml').read_text(),'[workflow]\nquick_lenses = "all"\n')
    def test_bmad7_is_told_by_the_exact_repository_in_a_well_formed_lock(self):
        lock=self.project/'skills-lock.json'
        self.assertFalse(m.bmad7_lock(self.project));self.assertEqual(m.bmad_major(self.project),6)
        yes=['bmad-code-org/BMAD-METHOD','BMAD-Code-Org/bmad-method','https://github.com/bmad-code-org/BMAD-METHOD.git',
             'git@github.com:bmad-code-org/BMAD-METHOD.git','github.com/bmad-code-org/BMAD-METHOD/']
        no=['someone/BMAD-METHOD-examples','someone/BMAD-METHOD','bmad-code-org/BMAD-METHOD-fork','','x/bmad-code-org/BMAD-METHOD']
        for source in yes:
            lock.write_text(json.dumps({'skills':{'bmad':{'source':source}}}));self.assertTrue(m.bmad7_lock(self.project),source)
        for source in no:
            lock.write_text(json.dumps({'skills':{'bmad':{'source':source}}}));self.assertFalse(m.bmad7_lock(self.project),source)
        for text in ['{not json','null','[]','{"skills":null}','{"skills":[]}','{"skills":{"bmad":null}}','{"skills":{"bmad":"x"}}',
                     '{"skills":{"bmad":{"source":7}}}','{"skills":{"other":{"source":"bmad-code-org/BMAD-METHOD"}}}']:
            lock.write_text(text);self.assertFalse(m.bmad7_lock(self.project),text);self.assertEqual(m.bmad_major(self.project),6)
    def test_bmad6_customization_is_written_exactly_as_before_bmad7_support(self):
        # Review findings: BMAD 6 must not gain the BMAD 7 `review = "none"` check, and its output must not
        # move. The expected text was produced by this function as it stood before BMAD 7 support.
        expected=json.loads((SOURCE/'tests/fixtures/bmad6-customize-expected.json').read_text())
        root=self.project/'_bmad/custom';root.mkdir(parents=True)
        for name in expected['out']:(root/name).write_text(expected['src'])
        m.customize(self.project,'bmad-build-auto',m.Writer())
        for name,text in expected['out'].items():self.assertEqual((root/name).read_text(),text,name)
        self.assertEqual(tomllib.loads((root/'bmad-build-auto.user.toml').read_text())['workflow']['review'],'none')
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
