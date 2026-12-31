// JXA bridge. Only the launch operation creates an instance. No name-based event routing.
ObjC.import('AppKit')
function code(s) {
    return s.split('').reduce((v, c) => v * 256 + c.charCodeAt(0), 0)
}
function identity(app) {
    return {pid: app.processIdentifier, started: ObjC.unwrap(app.launchDate.description),
            path: ObjC.unwrap(app.bundleURL.path), executable: ObjC.unwrap(app.executableURL.path)}
}
function matches(app, expected) {
    const id = identity(app)
    return id.pid === expected.pid && id.started === expected.started &&
           id.path === expected.path && id.executable === expected.executable && !app.terminated
}
function run() {
    const data = $.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile
    const input = JSON.parse(ObjC.unwrap($.NSString.alloc.initWithDataEncoding(data, 4)))
    const ws = $.NSWorkspace.sharedWorkspace
    const running = $.NSRunningApplication.runningApplicationsWithBundleIdentifier('com.adobe.Photoshop')
    const apps = []
    for (let i = 0; i < running.count; i++) apps.push(running.objectAtIndex(i))
    if (input.op === 'list') {
        return JSON.stringify(apps.map(a => ({id: identity(a), ready: a.finishedLaunching,
                                              active: a.active})))
    }
    const primary = apps.find(a => matches(a, input.primary))
    if (!primary || !primary.finishedLaunching) throw Error('Photoshop 主进程已变化')
    if (input.op === 'launch' && apps.length === 1) {
        // NSWorkspaceLaunchNewInstance | NSWorkspaceLaunchWithoutActivation.
        // Use the instance returned by Launch Services, never infer ownership from PID order.
        const error = Ref()
        const worker = ws.launchApplicationAtURLOptionsConfigurationError(
            primary.bundleURL, 0x80000 | 0x200, $.NSDictionary.dictionary, error)
        if (ObjC.unwrap(error[0]) || !worker || worker.processIdentifier === primary.processIdentifier)
            throw Error('未能后台创建独立 Photoshop')
        return JSON.stringify(identity(worker))
    }
    if (input.op !== 'send' || apps.length !== 2) throw Error('Photoshop 实例数量已变化')
    const worker = apps.find(a => matches(a, input.worker))
    if (!worker || !worker.finishedLaunching || worker.processIdentifier === primary.processIdentifier ||
        input.worker.executable !== input.primary.executable) throw Error('Photoshop 专用进程已变化')
    const D = $.NSAppleEventDescriptor
    const target = D.descriptorWithProcessIdentifier(worker.processIdentifier)
    const event = D.appleEventWithEventClassEventIDTargetDescriptorReturnIDTransactionID(
        code('misc'), code('DjxM'), target, -1, 0)
    event.setParamDescriptorForKeyword(D.descriptorWithString(input.script), code('----'))
    if (worker.active || ws.frontmostApplication.processIdentifier === worker.processIdentifier)
        throw Error('PHOTOSHOP_FOREGROUND')
    if (worker.terminated || primary.terminated) throw Error('Photoshop 进程已退出')
    // Wait for a reply, never interact, never reconnect to a different process.
    const err = Ref()
    const reply = event.sendEventWithOptionsTimeoutError(0x03 | 0x10 | 0x80, 120, err)
    if (ObjC.unwrap(err[0])) throw Error(ObjC.unwrap(err[0].description))
    const message = ObjC.unwrap(reply.paramDescriptorForKeyword(code('errs')).stringValue)
    if (message) throw Error(message)
    const result = ObjC.unwrap(reply.paramDescriptorForKeyword(code('----')).stringValue)
    if (typeof result !== 'string') throw Error('Photoshop 未返回结果')
    return result
}
