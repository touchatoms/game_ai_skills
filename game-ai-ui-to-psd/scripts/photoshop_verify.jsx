// ExtendScript. The caller supplies a uniquely named PSD copy and a fresh PNG path.
(function (input, output) {
    var before = app.documents.length, previous = before ? app.activeDocument : null;
    var dialogs = app.displayDialogs, doc = null, stage = "open";
    var src = new File(input), png = new File(output), rows = [];

    function inspect(parent, depth) {
        // Match PSD record order (bottom to top), including hidden layers and groups.
        for (var i = parent.layers.length - 1; i >= 0; i--) {
            var layer = parent.layers[i], kind;
            if (layer.typename == "LayerSet") kind = "group";
            else if (layer.kind == LayerKind.SMARTOBJECT) kind = "smartobject";
            else if (layer.kind == LayerKind.TEXT) kind = "type";
            else if (layer.kind == LayerKind.NORMAL) kind = "pixel";
            else kind = String(layer.kind);
            rows.push([depth, kind, layer.visible ? 1 : 0, encodeURIComponent(layer.name)].join("\t"));
            if (kind == "group") inspect(layer, depth + 1);
        }
    }

    try {
        app.displayDialogs = DialogModes.NO;
        if (!src.exists || png.exists) throw Error("Invalid temporary paths");
        var opened = app.open(src);
        if (!opened || app.documents.length <= before || opened.name != src.name)
            throw Error("Photoshop did not open the temporary copy");
        doc = opened;
        stage = "layers";
        rows.push(["OK", app.version, doc.width.as("px"), doc.height.as("px"),
                   String(doc.mode), String(doc.bitsPerChannel)].join("\t"));
        inspect(doc, 0);
        stage = "preview";
        doc.saveAs(png, new PNGSaveOptions(), true, Extension.LOWERCASE);
        return rows.join("\n");
    } catch (err) {
        return ["ERROR", app.version, stage, err.number, encodeURIComponent(err.message)].join("\t");
    } finally {
        try {
            if (doc) doc.close(SaveOptions.DONOTSAVECHANGES);
        } finally {
            try { if (previous) app.activeDocument = previous; }
            finally { app.displayDialogs = dialogs; }
        }
    }
})
