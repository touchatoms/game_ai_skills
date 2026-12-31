(function (cfg, out) {
    var prev = app.documents.length ? app.activeDocument : null, doc = null;
    var old = app.displayDialogs, unit = app.preferences.rulerUnits, type = app.preferences.typeUnits;
    var c = charIDToTypeID, s = stringIDToTypeID;
    function placement() {
        var ref = new ActionReference();
        ref.putEnumerated(c('Lyr '), c('Ordn'), c('Trgt'));
        var q = executeActionGet(ref).getObjectValue(s('smartObjectMore')).getList(s('transform'));
        return [q.getDouble(0), q.getDouble(1), q.getDouble(2)-q.getDouble(0), q.getDouble(5)-q.getDouble(1)];
    }
    function bounds(l) {
        var a = l.bounds;
        return [a[0].as('px'), a[1].as('px'), a[2].as('px')-a[0].as('px'), a[3].as('px')-a[1].as('px')];
    }
    var complete = false, failure = null;
    function buildLayers() {
        var blank = doc.activeLayer, g = null, last = '';
        for (var i=0; i<cfg.layers.length; i++) {
            var e=cfg.layers[i], l, b, v;
            if (e.group!=last) { g=doc.layerSets.add(); g.name=e.group; last=e.group; }
            if (e.file) {
                var place=new ActionDescriptor();
                place.putPath(c('null'), File(e.file));
                executeAction(c('Plc '), place, DialogModes.NO);
                l=doc.activeLayer;
                if (l.kind!=LayerKind.SMARTOBJECT) throw Error('Expected embedded smart object: '+e.file);
                l.move(g, ElementPlacement.INSIDE);
                doc.activeLayer=l;
                b=e.full; v=placement();
                // Photoshop uses the original document inside the object, even when Place auto-fits it.
                l.resize(100*b[2]/v[2], 100*b[3]/v[3], AnchorPosition.MIDDLECENTER);
                v=placement();
                l.translate(UnitValue(b[0]-v[0],'px'), UnitValue(b[1]-v[1],'px'));
            } else {
                b=e.box; l=g.artLayers.add(); l.kind=LayerKind.TEXT;
                var t=l.textItem, color=new SolidColor();
                t.contents=e.text; t.font=e.font; t.size=UnitValue(e.size,'pt');
                t.justification=Justification.LEFT; t.position=[b[0],b[1]+b[3]];
                color.rgb.hexValue=e.color.replace('#',''); t.color=color;
                v=bounds(l); t.size=UnitValue(e.size*b[3]/v[3],'pt');
                v=bounds(l); t.horizontalScale=100*b[2]/v[2]; v=bounds(l);
                l.translate(UnitValue(b[0]+(b[2]-v[2])/2-v[0],'px'),UnitValue(b[1]+(b[3]-v[3])/2-v[1],'px'));
            }
            l.name=e.name;
        }
        blank.remove();
        complete = true;
    }
    function batch() {
        try { buildLayers(); } catch (err) { failure = err; }
    }
    try {
        if (File(out).exists) throw Error('Output exists');
        app.displayDialogs = DialogModes.NO;
        app.preferences.rulerUnits = Units.PIXELS;
        app.preferences.typeUnits = TypeUnits.POINTS;
        doc = app.documents.add(cfg.canvas[0], cfg.canvas[1], 72, 'UI', NewDocumentMode.RGB,
                                DocumentFill.TRANSPARENT, 1, BitsPerChannelType.EIGHT, 'sRGB IEC61966-2.1');
        // One history state for the new document only. Never save an incomplete batch.
        doc.suspendHistory('Place UI layers', 'batch()');
        if (failure) throw failure;
        if (!complete) throw Error('Incomplete Photoshop layout');
        var opt=new PhotoshopSaveOptions();
        opt.layers=true; opt.maximizeCompatibility=true;
        doc.saveAs(File(out), opt, true, Extension.LOWERCASE);
        return "SAVED";
    } finally {
        try { if (doc) doc.close(SaveOptions.DONOTSAVECHANGES); }
        finally {
            try { if (prev) app.activeDocument=prev; }
            finally {
                try { app.preferences.rulerUnits=unit; }
                finally {
                    try { app.preferences.typeUnits=type; }
                    finally { app.displayDialogs=old; }
                }
            }
        }
    }
})
