import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import call, patch


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/open-decider-review.py'
SPEC = importlib.util.spec_from_file_location('open_decider_review', SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

REPO = 'closure-labs/foundation'
ACTOR = 'maintainer'
BOT = 'cl-decider[bot]'
SHA = 'a' * 40
OTHER_SHA = 'b' * 40
BRANCH = 'decider/pr-63'
URL = f'https://github.com/{REPO}/pull/64'


class DeciderReviewTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            'state': 'open', 'draft': False, 'user': {'login': ACTOR},
            'title': 'Title', 'body': 'Body', 'base': {'ref': 'main', 'repo': {'full_name': REPO}},
            'head': {'sha': SHA, 'repo': {'full_name': REPO}},
        }
        self.handoff = {
            'state': 'open', 'draft': False, 'user': {'login': BOT}, 'html_url': URL,
            'base': {'ref': 'main', 'repo': {'full_name': REPO}},
            'head': {'ref': BRANCH, 'sha': SHA, 'repo': {'full_name': REPO}},
        }

    def run_handoff(self, sha=SHA):
        return MODULE.open_review(REPO, '63', sha, ACTOR, BOT)

    def test_creates_a_branch_at_the_exact_commit_and_opens_review(self):
        with patch.object(MODULE, 'api', side_effect=[self.source, [], {}, self.handoff]) as api:
            self.assertEqual(self.run_handoff(), URL)
        self.assertEqual(api.call_args_list[2:], [
            call(f'repos/{REPO}/git/refs', 'POST', {'ref': f'refs/heads/{BRANCH}', 'sha': SHA}),
            call(f'repos/{REPO}/pulls', 'POST', {
                'base': 'main', 'head': BRANCH, 'title': 'Title',
                'body': f'Review handoff for #63 at `{SHA}`.\n\nBody',
            }),
        ])

    def test_stale_head_and_other_authors_are_rejected_before_writes(self):
        with patch.object(MODULE, 'api', return_value=self.source) as api:
            with self.assertRaisesRegex(ValueError, 'open, ready, same-repository PR'):
                self.run_handoff(OTHER_SHA)
            api.assert_called_once()
            api.reset_mock()
            self.source['user']['login'] = 'someone-else'
            with self.assertRaisesRegex(ValueError, 'open, ready, same-repository PR'):
                self.run_handoff()
            api.assert_called_once()

    def test_release_handoff_preserves_the_source_base(self):
        base = 'release-0.8'
        self.source['base']['ref'] = base
        self.handoff['base']['ref'] = base
        with patch.object(MODULE, 'api', side_effect=[self.source, [], {}, self.handoff]) as api:
            self.assertEqual(self.run_handoff(), URL)
        self.assertEqual(api.call_args_list[1],
                         call(f'repos/{REPO}/pulls?state=open&base={base}&head=closure-labs%3Adecider%2Fpr-63'))
        self.assertEqual(api.call_args_list[2],
                         call(f'repos/{REPO}/git/refs', 'POST', {'ref': f'refs/heads/{BRANCH}', 'sha': SHA}))
        self.assertEqual(api.call_args.args[2]['base'], base)

    def test_unsupported_release_branch_names_are_rejected_before_writes(self):
        for base in ('feature', 'release/0.8', 'release-0', 'release-00.8', 'release-0.08', 'release-0.8.4', 'release-0.8-rc1'):
            with self.subTest(base=base), patch.object(MODULE, 'api', return_value=self.source) as api:
                self.source['base']['ref'] = base
                with self.assertRaisesRegex(ValueError, r'main or release-MAJOR\.MINOR'):
                    self.run_handoff()
                api.assert_called_once()

    def test_draft_or_forked_source_is_rejected_before_writes(self):
        for changes in ({'draft': True}, {'head': {'sha': SHA, 'repo': {'full_name': 'fork/foundation'}}}):
            with self.subTest(changes=changes), patch.object(MODULE, 'api', return_value=self.source | changes) as api:
                with self.assertRaisesRegex(ValueError, 'open, ready, same-repository PR'):
                    self.run_handoff()
                api.assert_called_once()

    def test_matching_existing_handoff_is_reused(self):
        with patch.object(MODULE, 'api', side_effect=[self.source, [self.handoff]]) as api:
            self.assertEqual(self.run_handoff(), URL)
            self.assertEqual(api.call_count, 2)

    def test_handoff_for_a_different_base_cannot_be_reused_or_returned(self):
        self.source['base']['ref'] = 'release-0.8'
        for result in ([self.handoff], []):
            with self.subTest(existing=bool(result)):
                responses = [self.source, result] + ([] if result else [{}, self.handoff])
                with patch.object(MODULE, 'api', side_effect=responses) as api:
                    with self.assertRaisesRegex(ValueError, 'expected author, repository, branches and revision'):
                        self.run_handoff()
                self.assertEqual(api.call_count, len(responses))

    def test_wrong_existing_branch_is_never_moved(self):
        collision = subprocess.CalledProcessError(1, 'gh api')
        results = [self.source, [], collision, {'object': {'sha': OTHER_SHA}}]
        with patch.object(MODULE, 'api', side_effect=results) as api:
            with self.assertRaisesRegex(ValueError, 'branch already points to a different commit'):
                self.run_handoff()
            self.assertEqual(api.call_count, 4)

    def test_matching_branch_from_interrupted_run_is_reused(self):
        collision = subprocess.CalledProcessError(1, 'gh api')
        results = [self.source, [], collision, {'object': {'sha': SHA}}, self.handoff]
        with patch.object(MODULE, 'api', side_effect=results) as api:
            self.assertEqual(self.run_handoff(), URL)
            self.assertEqual(api.call_args.args[:2], (f'repos/{REPO}/pulls', 'POST'))
