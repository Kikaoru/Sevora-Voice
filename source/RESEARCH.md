# Sevora Voice 2.0 自定义音色

本地 SoundFile 解码后按能量筛选，重采样到 16 kHz。WavLM + ECAPA-TDNN 输出 256 维说话人向量，保存在 SQLite。实时转换沿用原来的流式模型，仅切换输入向量，不在实时线程重跑说话人编码器。source/voice_test.py 依次接受两个不同的 WAV 和 MP3 路径。使用合成独白和模拟音频设备验证了保存、重开、切换、试听和删除。以下保留原版测量记录。

# Sevora Voice 1.0 设计和测试记录

目标为 Windows x64 电脑上的普通话实时男声转女声。应用采用预训练的 MeanVC 2 和本地合成音色。均衡档优先保留语音清晰度，极速档面向抢话、游戏等对等待较敏感的场景。实际听感仍需结合使用者自己的麦克风判断。

## 查阅的论文与项目

- Ma 等，[MeanVC 2](https://arxiv.org/abs/2606.09050)，2026 年 6 月。论文第 3 节以分层掩码控制过去和未来信息，使用全局说话人向量和音色记忆建模。第 4 节用普通话数据评测，表 1 报告该论文设置下的首包延迟 109.88 ms。作者在单核 AMD EPYC 7542 上测量，文中的主观评分和延迟均不能直接当成本应用实测。
- Zheng 等，[X-VC](https://arxiv.org/abs/2604.12456)，2026 年 4 月。第 4–5 节和表 1 分开报告模型等待与 GPU 计算时间。该研究在中英文语音可懂度方面有参考价值，因此这里也分开记录计算耗时和整条模拟音频链的时间。
- [ASLP-lab/MeanVC2](https://github.com/ASLP-lab/MeanVC2) 及其 [runtime/run_rt.py](https://github.com/ASLP-lab/MeanVC2/blob/13acf84c1bf135ea5edad9c245b345289b06b33e/runtime/run_rt.py) 提供流式特征提取、跨块缓存、噪声复用及声码器衔接的工程参考。[Moonbox ONNX](https://huggingface.co/moonbox-dev/MeanVC2-ONNX) 提供与两套原模型对应的 ONNX 图，具体版本见授权文件。
- 对照 [RVC](https://github.com/RVC-Project/Retrieval-based-Voice-Conversion-WebUI)、[Seed-VC](https://github.com/Plachtaa/seed-vc)、[VCClient](https://github.com/w-okada/voice-changer)。这里需要免训练、可附带固定中文合成音色、纯本地运行、减少游戏时 GPU 竞争，因此选择 MeanVC 2。没有在同一台 Windows 设备上对所有方案做盲测或排名。

## 实现

麦克风和输出各有独立的 10 ms 回调。模型线程将输入带限重采样至 16 kHz，按 25 ms 窗和 10 ms 步长计算 80 维 Kaldi 风格对数滤波器组特征。Fast-U2++ 提取内容，DiT 结合目标音色生成特征，Vocos 与逆短时傅里叶变换重建语音。输出用历史帧交叠、渐变降噪门、亮度调节和软限幅平滑，再分别重采样至播放设备采样率。应用不经过文字转写，也不调用远程 API。

| 模式 | 每次送入 | 内容编码器 | 生成模型 | 每次生成的积分步数 |
|---|---:|---:|---:|---:|
| 极速 | 40 ms | 两路交错的 80 ms 状态 | 40 + 40 ms | 1 |
| 均衡 | 80 ms | 80 ms | 40 + 40 ms | 2 |
| 高音质 | 160 ms | 160 ms | 120 + 40 ms | 3 |

极速档让两组缓存交错工作，按 40 ms 更新观察值。均衡和高音质档按模型步长推进并保留未来帧。各档只缓存最近六个完整生成块的键和值。所有转换档都对语音重新合成，未设置原声直通。输入中断、模型报错或静音时不会把未经转换的麦克风数据复制到输出设备。

预设使用 [Kokoro v1.1-zh](https://huggingface.co/hexgrad/Kokoro-82M-v1.1-zh) 本地生成的三段不同中文女声，再用 WavLM-Large 和 ECAPA-TDNN 离线提取音色向量。应用只需加载每个音色的 256 个浮点数。男声示例也为本地合成。没有使用用户的私人录音。三段应用内试听取自均衡档，实时试说使用界面当前选择的档位和参数。

## 实测边界

Linux x86-64 虚拟 CPU，ONNX Runtime 1.24.4 CPUExecutionProvider，单线程每会话。每档循环处理 170 秒中文合成男声，中途换声。表中时间以毫秒计，包含特征提取、模型及后处理，无真实声卡。RTF 为计算用时与对应音频时长之比。

| 档位 | 平均计算 | P95 | 最慢一块 | RTF | 计算超过块长 |
|---|---:|---:|---:|---:|---:|
| 极速 | 15.41 | 18.30 | 41.76 | 0.385 | 1 / 4250 |
| 均衡 | 30.41 | 35.27 | 49.89 | 0.380 | 0 / 2125 |
| 高音质 | 38.45 | 53.18 | 70.89 | 0.240 | 0 / 1062 |

另用独立 10 ms 时钟模拟 48 kHz 麦克风、44.1 kHz 虚拟声卡和 48 kHz 耳机。用同一句普通话输入和输出的短时幅度相关峰估计时间差，扣除模拟设备启动时间差。两轮中极速约 210 ms，均衡约 260 ms，高音质约 440–460 ms。高音质第二轮两路合计出现 2 次缓冲空缺。在独立的界面操作测试中也观察到偶发缓冲空缺，可用增加缓冲选项缓解。此测量精度约 10 ms，取决于语句、机器负载及调度。没有包含真实音频硬件、Windows 驱动、通话软件或网络。

样本的有声段基频中位数用 Praat/Parselmouth 估算，搜索区间 65–430 Hz。男声约 113 Hz，均衡档清澈约 225 Hz、暖调约 214 Hz、轻甜约 241 Hz。合成样本只供比较，基频无法单独反映自然度，也不代表特定用户的转换结果。三档均通过该中文样本的本地模型推理。界面在 Qt 离屏环境测试，音频路由用模拟设备检查。Windows 启动器经过交叉编译和导入依赖检查，尚未在真实 Windows 上验证麦克风、驱动或通话。

## 源码和复测

主程序源码在相邻 app 目录，启动入口为 main.py。Windows 包内的运行时与模型已就位。在解压根目录双击 Check.cmd 即可快速自测。下列命令为可选的进一步检查，使用模拟设备，不会启用实体麦克风。

```powershell
.\runtime\python.exe -B .\source\soak_test.py
.\runtime\python.exe -B .\source\routing_test.py
.\runtime\python.exe -B .\source\lag_test.py
```

原生启动器从 source 目录用 Zig 0.13 构建。启动器仅运行同一软件包中的 Python 窗口程序。

```powershell
zig cc -target x86_64-windows-gnu -O2 -s -Wl,--subsystem,windows launcher.c launcher.rc -luser32 -o ..\Sevora.exe
```

optimize.py 是可选构建脚本，使用 ONNX 1.24.0 对原始 Moonbox int8 文件夹中三个图的常量反量化算子做等价改写，减少重复计算。发布包已处理。make_voices.py 只用于重建示例音色，依赖独立的 [Kokoro 多语言包](https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_1.tar.bz2) 及 Moonbox 的 speaker.onnx。文件清单和 SHA-256 在同目录 SHA256SUMS.txt。授权和原始出处见上级目录 licenses/NOTICES.txt。
