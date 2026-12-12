# Vector World — Rust Physics Kernel (`vector_rust_physics`)

可选的 PyO3 + Rapier3D 刚体模块。通过 `ensure_rust_bridge(game)` 创建独立物理世界，使用 `register_static_box` 和 `spawn_rigid_block` 显式注册支撑体和动态块。移除支撑体时会唤醒附近刚体，碰撞冲量可通过 `drain_crush_contacts` 读取。

桥接层最多注册 1,024 个动态块。安装扩展不会自动迁移场景或提高 Python 碎块预算。御厨子碎片由领域采样驱动，独立于原生扩展。

## Windows 一键安装与编译

1. 安装 Rust 工具链（首次仅需一次，默认一路回车即可）：
   ```powershell
   winget install Rustlang.Rustup
   ```
   装完后**重开终端**，确认 `rustc --version` 有输出。

2. 安装 `maturin` 并编译安装到当前 Python 环境：
   ```powershell
   pip install maturin
   cd engine/rust_physics
   maturin develop --release
   ```

3. 验证启用：
   ```powershell
   python -c "import vector_rust_physics as vp; print('Rust physics ready:', vp.engine_version())"
   ```
