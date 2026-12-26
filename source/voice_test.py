"""Run with two distinct authorized WAV and MP3 speech references as arguments."""
from routing_test import *
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'prefs.json'
    w=Mixer(devices,p)
    w.show();run_for(.1)
    for i,path in enumerate(sys.argv[1:3]):
        w.enroll(path,'测试'+str(i))
        run_for(60,lambda:not w.importing)
        assert not warnings and w.selected()==3+i,(warnings,w.selected())
        print('import',w.selected())
    w.ask_name=lambda *_:'测试改名'
    w.rename_voice()
    w.close();run_for(.2)
    w=Mixer(devices,p);w.show();run_for(.25)
    assert w.selected()==4 and w.custom.currentText()=='测试改名'
    print('restored')
    w.primary.click()
    run_for(12,lambda:w.job is None or w.job.state.phase=='变声中')
    job=w.job
    assert job and job.state.phase=='变声中',warnings
    for k in (3,1,4):
        if k<3:w.voice.button(k).click()
        else:w.custom.setCurrentIndex(w.custom.findData(k))
        run_for(1.4)
        assert job is w.job and job.options.voice==k and len(handlers)==2,(warnings,job.options)
        assert np.max(np.abs(np.concatenate(handlers[0].audio[-80:])))>.01
        print('switched',k)
    w.primary.click();run_for(4,lambda:w.job is None)
    assert not w.job
    w.demo.click();run_for(25,lambda:w.job is None)
    assert not warnings and not w.job and len(handlers)>2,warnings
    QMessageBox.question=lambda *_:QMessageBox.Yes
    w.delete_voice()
    assert 4 not in w.bank.load() and w.selected()<3
    w.close()
    print('PASS')
