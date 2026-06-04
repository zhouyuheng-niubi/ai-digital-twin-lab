import re

with open('backend/app/static/index.html', 'r') as f:
    content = f.read()

start_idx = content.find('async function renderEnergy()')
end_idx = content.find('function enterBigScreen()')

if start_idx != -1 and end_idx != -1:
    before = content[:start_idx]
    target = content[start_idx:end_idx]
    after = content[end_idx:]
    
    target = target.replace('\\`', '`')
    target = target.replace('\\${', '${')
    
    with open('backend/app/static/index.html', 'w') as f:
        f.write(before + target + after)
    print('Fixed renderEnergy function.')
else:
    print('Could not find renderEnergy block.')
