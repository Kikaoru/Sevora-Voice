"""Estimate lag with separate 10 ms clocks using the synthetic demo.
This is NOT a device loopback measurement. Do not use for a hardware latency claim.
"""
from routing_test import a, devices, np, handlers, run_for
from audio import EnginePool,Plan,Run,Options
pool=EnginePool()
for quality,fast in [(False,True),(False,False),(True,False)]:
 handlers.clear()
 mi,ou,monitor=devices[0][0],*devices[1]
 p=Plan('live',mi,ou,monitor,quality,fast=fast)
 work=Run(p,Options(),pool)
 work.start()
 run_for(12,lambda:work.state.phase=='变声中' or work.state.finish)
 run_for(5.5)
 work.stop();work.join()
 assert not work.state.error,work.state.error
 src,output=handlers[-1],handlers[0]
 aa,bb=[np.mean(np.abs(h.audio),axis=1)[:530] for h in (src,output)]
 def cc(i):
    return np.corrcoef(aa[0:430],bb[i:i+430])[0,1]
 lags=[cc(i) for i in range(65)]
 start_offset=(output.t0-src.t0)*1000
 print('fast' if fast else 'quality' if quality else 'balanced', 'envelope lag ms',round(int(np.argmax(lags))*10+start_offset,1),'correlation',round(float(max(lags)),3),'buffer events',work.state.drop)
 assert max(lags)>.55

