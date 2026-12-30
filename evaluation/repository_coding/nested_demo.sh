#!/usr/bin/env bash
# Reads two repositories. Run only with trusted historical Ozma tests.
set -euo pipefail
siblings=${1:-..}
work=$(mktemp -d)
ozma=$siblings/ozma
tip=621a27681adcaea550cf7205e69987624773e34c
file=tests/unit/controller/test_saas_management.py
mkdir -p "$work/old/controller" "$work/old/$(dirname "$file")"
for path in controller/saas_management.py "$file"; do
    git -C "$ozma" show "$tip^:$path" > "$work/old/$path"
done
cp -r "$work/old" "$work/proposal"

# Give two original lessons and then one deliberately constructed contrast.
teach=(python -m scripts.ocelot_code --learn-edits --unit auto --json --explain)
"${teach[@]}" --root "$siblings/ozagia" --file tests/test_markdown_edit.py \
    --from-commit 48c7471296d700f98d53b23e3bfa8416cde96baf test_four_dashes_do_not_close_frontmatter \
    --describe-edit 'change apply_markdown_edit_script into reviewed_markdown' \
    --save-session "$work/one" > "$work/one.json" || test "$?" -eq 2
lesson=$(python -c 'import sys,json; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/one.json")
"${teach[@]}" --root "$siblings/ozagia" --file src/ozagia/harness/structured_output.py \
    --from-commit 2362d44f57a7bf0a528a5069ab4f667ed46a8144 loads_model_json \
    --describe-edit 'change json.loads into _loads_strict_json' --lesson "$lesson" \
    --load-session "$work/one" --save-session "$work/two" > "$work/two.json"
git init -q --template= "$work/new"
for name in 'panel.load().show' 'panel.render'; do
    printf 'def draw(data):\n    return %s(data)\n' "$name" > "$work/new/sample.py"
    git -C "$work/new" add sample.py
    git -C "$work/new" -c user.email=teacher@example.org -c user.name=Teacher -c commit.gpgsign=false \
        -c core.hooksPath=/dev/null commit -qm 'Teaching example'
done
"${teach[@]}" --root "$work/new" --file sample.py --from-commit HEAD draw \
    --describe-edit 'change panel.load().show into panel.render' --lesson "$lesson" \
    --load-session "$work/two" --save-session "$work/three" > "$work/three.json"

python -m scripts.ocelot_code --root "$work/old" --file "$file" --load-session "$work/three" \
    --ask-edit 'change asyncio.get_event_loop().run_until_complete into asyncio.run' \
    --target-site 30:12 --explain > "$work/preview.patch"
cat "$work/preview.patch"
git -C "$work/proposal" apply --no-index "$work/preview.patch"
git -C "$ozma" show "$tip^:$file" | cmp - "$work/old/$file"
git -C "$ozma" show "$tip:$file" | cmp - "$work/proposal/$file"
printf 'The proposal matches the entire file at %s. Workspace %s\n' "$tip" "$work"
python -V
python -I "$work/old/$file" -q || printf 'Original suite failed\n'
python -I "$work/proposal/$file" -q
