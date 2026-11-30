"""Create importable text Unity fixtures, including intentionally broken references."""
import json
from pathlib import Path

GOOD='11111111111111111111111111111111'
MISSING='eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee'
MAT='22222222222222222222222222222222'

def make_project(root):
    root=Path(root)
    for folder in ('Assets/Fixtures','ProjectSettings','Packages'):
        (root/folder).mkdir(parents=True,exist_ok=True)
    (root/'ProjectSettings/ProjectVersion.txt').write_text('m_EditorVersion: 2022.3.62f1\n',encoding='utf-8')
    (root/'Packages/manifest.json').write_text('{"dependencies":{}}',encoding='utf-8')
    def save(name,text,guid=None):
        p=root/'Assets/Fixtures'/name; p.write_text(text,encoding='utf-8')
        if guid: Path(str(p)+'.meta').write_text('fileFormatVersion: 2\nguid: '+guid+'\n',encoding='utf-8')
    def prefab(extra='',duplicate=False):
        result='%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n'
        for go,tf,name,parent,children in [(1,4,'Panel',0,[14,24] if duplicate else [14]),(11,14,'Icon',4,[])]+([(21,24,'Icon',4,[])] if duplicate else []):
            comps=f'  - component: {{fileID: {tf}}}\n'
            if go==11: comps+='  - component: {fileID: 12}\n'
            result+=f'--- !u!1 &{go}\nGameObject:\n  m_ObjectHideFlags: 0\n  m_Component:\n{comps}  m_Layer: 0\n  m_Name: {name}\n  m_TagString: Untagged\n  m_IsActive: {0 if go==11 else 1}\n'
            childtext='\n'.join(f'  - {{fileID: {x}}}' for x in children)
            result+=f'--- !u!4 &{tf}\nTransform:\n  m_ObjectHideFlags: 0\n  m_GameObject: {{fileID: {go}}}\n  m_LocalRotation: {{x: 0, y: 0, z: 0, w: 1}}\n  m_LocalPosition: {{x: 0, y: 0, z: 0}}\n  m_LocalScale: {{x: 1, y: 1, z: 1}}\n  m_Children: '+ ('\n'+childtext+'\n' if children else '[]\n')+f'  m_Father: {{fileID: {parent}}}\n'
        result+='--- !u!212 &12\nSpriteRenderer:\n  m_GameObject: {fileID: 11}\n  m_Enabled: 1\n  m_Materials:\n  - {fileID: 0}\n  m_Sprite: {fileID: 0}\n'
        return result+extra
    save('Panel.prefab',prefab(),GOOD)
    save('Duplicate.prefab',prefab(duplicate=True),'33333333333333333333333333333333')
    save('BrokenMaterial.prefab',prefab().replace('  - {fileID: 0}',f'  - {{fileID: 2100000, guid: {MISSING}, type: 2}}'),'44444444444444444444444444444444')
    save('Texture.mat','%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!21 &2100000\nMaterial:\n  m_Name: Texture\n  m_Shader: {fileID: 0}\n  m_SavedProperties:\n    m_TexEnvs:\n    - _MainTex:\n        m_Texture: {fileID: 2800000, guid: '+MISSING+', type: 3}\n',MAT)
    save('UsesTexture.prefab',prefab().replace('  - {fileID: 0}',f'  - {{fileID: 2100000, guid: {MAT}, type: 2}}'),'55555555555555555555555555555555')
    # Minimal variant referencing the base; static scan must not claim its effective tree is resolved.
    save('Variant.prefab','%YAML 1.1\n%TAG !u! tag:unity3d.com,2011:\n--- !u!1001 &100100000\nPrefabInstance:\n  m_ObjectHideFlags: 0\n  serializedVersion: 2\n  m_Modification:\n    m_TransformParent: {fileID: 0}\n    m_Modifications:\n    - target: {fileID: 11, guid: '+GOOD+', type: 3}\n      propertyPath: m_Name\n      value: RenamedIcon\n      objectReference: {fileID: 0}\n    m_RemovedComponents: []\n    m_RemovedGameObjects: []\n    m_AddedGameObjects: []\n    m_AddedComponents: []\n  m_SourcePrefab: {fileID: 100100000, guid: '+GOOD+', type: 3}\n','66666666666666666666666666666666')
    code='''using UnityEngine;
public class FixtureLookup : MonoBehaviour {
    public Transform root;
    public string dynamicPath;
    void Check() {
        root.Find("Icon");
        root.Find("Typo");
        root.Find("Icon").GetComponent<Camera>();
        root.Find(dynamicPath);
    }
}
'''
    save('FixtureLookup.cs',code,'77777777777777777777777777777777')
    mappings=[]
    for line in (6,7,8,9):
        mappings.append(dict(code='Assets/Fixtures/FixtureLookup.cs',receiver='root',line=line,resource='Assets/Fixtures/Panel.prefab',root_file_id='1',mapping_file='Assets/Fixtures/FixtureLookup.cs',mapping_line=3,api='Transform.Find',semantic_reviewed=True))
    (root/'bindings.json').write_text(json.dumps(mappings,indent=2),encoding='utf-8')
    return mappings

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser(); p.add_argument('--out',required=True,type=Path)
    a=p.parse_args()
    if a.out.exists(): p.error('fixture output must be new')
    make_project(a.out)
