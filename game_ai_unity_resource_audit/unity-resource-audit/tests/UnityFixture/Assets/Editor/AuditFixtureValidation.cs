using System;
using System.IO;
using UnityEditor;
using UnityEngine;

// Run on a disposable copy: -batchmode -quit -projectPath <copy> -executeMethod AuditFixtureValidation.Run
public static class AuditFixtureValidation {
    static void Check(bool condition, string message) {
        if (!condition) throw new Exception("Fixture validation failed: " + message);
    }
    public static void Run() {
        var panel = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Fixtures/Panel.prefab");
        Check(panel != null, "base prefab import");
        var icon = panel.transform.Find("Icon");
        Check(icon != null && !icon.gameObject.activeSelf, "inactive Transform.Find is valid");
        Check(panel.transform.Find("Typo") == null, "bad path");
        Check(icon.GetComponent<Camera>() == null, "missing component");
        Check(icon.GetComponent<SpriteRenderer>() != null, "sprite renderer import");
        Check(icon.GetComponent<SpriteRenderer>().sprite == null, "legal optional sprite");
        var duplicate = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Fixtures/Duplicate.prefab");
        int same = 0;
        foreach (Transform child in duplicate.transform) if (child.name == "Icon") same++;
        Check(same == 2, "duplicate siblings retained");
        var broken = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Fixtures/BrokenMaterial.prefab");
        var renderer = broken.transform.Find("Icon").GetComponent<SpriteRenderer>();
        Check(renderer.sharedMaterials.Length > 0 && renderer.sharedMaterials[0] == null, "broken material reference");
        var material = AssetDatabase.LoadAssetAtPath<Material>("Assets/Fixtures/Texture.mat");
        Check(material != null, "material import");
        var serialized = new SerializedObject(material);
        var pairs = serialized.FindProperty("m_SavedProperties.m_TexEnvs");
        Check(pairs != null && pairs.arraySize > 0, "saved texture slot");
        var texture = pairs.GetArrayElementAtIndex(0).FindPropertyRelative("second.m_Texture");
        Check(texture != null && texture.objectReferenceValue == null, "broken texture reference");
        var variant = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Fixtures/Variant.prefab");
        Check(variant != null && variant.transform.Find("RenamedIcon") != null, "effective variant override");
        Debug.Log("AUDIT_FIXTURE_EDITOR_PASS");
        File.WriteAllText("editor-validation.json", "{\"status\":\"passed\"}");
    }
}
