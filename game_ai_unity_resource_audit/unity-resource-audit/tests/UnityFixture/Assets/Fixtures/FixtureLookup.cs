using UnityEngine;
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
