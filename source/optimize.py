"""Offline build step. Rewrite constant DQ as ordinary constant operations.
Model provenance and license in ../licenses. No training and no extra quantization.
"""
import onnx
from onnx import helper as h, numpy_helper as nh, TensorProto
from pathlib import Path
import numpy as np, hashlib
def optimize(path, dest):
    model=onnx.load(path)
    g=model.graph
    weights={v.name:v for v in g.initializer}
    nodes=[]
    removed=[]
    for n in g.node:
        if n.op_type!='DequantizeLinear':
            nodes.append(n)
            continue
        q,s,z=n.input
        assert not np.any(nh.to_array(weights[z]))
        axis=n.attribute[0].i
        shape=[1]*len(weights[q].dims)
        shape[axis]=-1
        old=weights[s]
        old.CopyFrom(nh.from_array(nh.to_array(old).reshape(shape).copy(),s))
        nodes.append(h.make_node('Cast',[q],[q+'float'],to=TensorProto.FLOAT))
        nodes.append(h.make_node('Mul',[q+'float',s],n.output))
        removed.append(z)
    del g.node[:]
    g.node.extend(nodes)
    for z in set(removed): g.initializer.remove(weights[z])
    onnx.checker.check_model(model)
    onnx.save(model,dest)
    print(dest,hashlib.sha256(Path(dest).read_bytes()).hexdigest())
if __name__=='__main__':
    import sys
    root=Path(__file__).resolve().parents[1]
    for name in ['dit_40ms','dit_120ms','vocoder']:
        optimize(Path(sys.argv[1])/(name+'.onnx'),root/'models'/(name+'.onnx'))
