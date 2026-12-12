use std::collections::HashMap;

use pyo3::prelude::*;
use rapier3d::prelude::*;

/// Output snapshot for one dynamic rigid block after a simulation step.
type BlockStepResult = (
    u64,                  // block_id
    (f32, f32, f32),      // translation (x, y, z)
    (f32, f32, f32, f32), // rotation quaternion (x, y, z, w)
    (f32, f32, f32),      // linear velocity (vx, vy, vz)
    bool,                 // is_sleeping
);

/// Contact crush point emitted when structural impact/leaning impulse exceeds threshold.
type CrushContact = (f32, f32, f32, f32); // (x, y, z, impulse)

#[pyclass]
pub struct RustRigidWorld {
    gravity: Vector<Real>,
    integration_parameters: IntegrationParameters,
    physics_pipeline: PhysicsPipeline,
    island_manager: IslandManager,
    broad_phase: DefaultBroadPhase,
    narrow_phase: NarrowPhase,
    rigid_body_set: RigidBodySet,
    collider_set: ColliderSet,
    impulse_joint_set: ImpulseJointSet,
    multibody_joint_set: MultibodyJointSet,
    ccd_solver: CCDSolver,
    query_pipeline: QueryPipeline,

    next_id: u64,
    dynamic_bodies: HashMap<u64, RigidBodyHandle>,
    static_colliders: HashMap<u64, ColliderHandle>,
    ground_handle: Option<ColliderHandle>,
}

#[pymethods]
impl RustRigidWorld {
    #[new]
    #[pyo3(signature = (gravity_y=-24.0, ground_y=0.0))]
    fn new(gravity_y: f32, ground_y: f32) -> Self {
        let mut collider_set = ColliderSet::new();
        let ground = ColliderBuilder::cuboid(5500.0, 1.0, 5500.0)
            .translation(vector![0.0, ground_y - 1.0, 0.0])
            .friction(0.86)
            .restitution(0.05)
            .build();
        let ground_handle = collider_set.insert(ground);

        let mut params = IntegrationParameters::default();
        params.dt = 1.0 / 60.0;
        params.num_solver_iterations = std::num::NonZeroUsize::new(8).unwrap();

        let mut world = Self {
            gravity: vector![0.0, gravity_y, 0.0],
            integration_parameters: params,
            physics_pipeline: PhysicsPipeline::new(),
            island_manager: IslandManager::new(),
            broad_phase: DefaultBroadPhase::new(),
            narrow_phase: NarrowPhase::new(),
            rigid_body_set: RigidBodySet::new(),
            collider_set,
            impulse_joint_set: ImpulseJointSet::new(),
            multibody_joint_set: MultibodyJointSet::new(),
            ccd_solver: CCDSolver::new(),
            query_pipeline: QueryPipeline::new(),
            next_id: 1,
            dynamic_bodies: HashMap::new(),
            static_colliders: HashMap::new(),
            ground_handle: Some(ground_handle),
        };
        world.query_pipeline.update(&world.collider_set);
        world
    }

    /// Add an immovable static building/wall/floor AABB collider and return its handle ID.
    #[pyo3(signature = (center, half_extents, friction=0.82, restitution=0.05))]
    fn add_static_box(
        &mut self,
        center: (f32, f32, f32),
        half_extents: (f32, f32, f32),
        friction: f32,
        restitution: f32,
    ) -> u64 {
        let id = self.next_id;
        self.next_id += 1;
        let col = ColliderBuilder::cuboid(
            half_extents.0.max(0.05),
            half_extents.1.max(0.05),
            half_extents.2.max(0.05),
        )
        .translation(vector![center.0, center.1, center.2])
        .friction(friction)
        .restitution(restitution)
        .build();
        let handle = self.collider_set.insert(col);
        self.static_colliders.insert(id, handle);
        id
    }

    /// Remove a static building box and automatically wake every dynamic rigid body
    /// leaning against or resting on it so secondary collapses trigger naturally.
    #[pyo3(signature = (static_id, wake_margin=0.75))]
    fn remove_static_box(&mut self, static_id: u64, wake_margin: f32) -> usize {
        let Some(handle) = self.static_colliders.remove(&static_id) else {
            return 0;
        };
        let mut woken = 0usize;
        if let Some(col) = self.collider_set.get(handle) {
            let aabb = col.compute_aabb();
            let margin = vector![wake_margin, wake_margin, wake_margin];
            let expanded = Aabb::new(aabb.mins - margin, aabb.maxs + margin);
            self.query_pipeline.update(&self.collider_set);
            let mut to_wake: Vec<RigidBodyHandle> = Vec::new();
            self.query_pipeline
                .colliders_with_aabb_intersecting_aabb(&expanded, |&ch| {
                    if let Some(c) = self.collider_set.get(ch) {
                        if let Some(parent) = c.parent() {
                            to_wake.push(parent);
                        }
                    }
                    true
                });
            for bh in to_wake {
                if let Some(rb) = self.rigid_body_set.get_mut(bh) {
                    if rb.is_dynamic() {
                        rb.wake_up(true);
                        woken += 1;
                    }
                }
            }
        }
        self.collider_set.remove(
            handle,
            &mut self.island_manager,
            &mut self.rigid_body_set,
            true,
        );
        woken
    }

    /// Spawn a dynamic rigid block with either a single box or a compound list of sub-boxes
    /// (`local_boxes`: list of `(lx, ly, lz, hx, hy, hz)`).
    #[pyo3(signature = (
        position,
        half_extents,
        linvel=(0.0, 0.0, 0.0),
        angvel=(0.0, 0.0, 0.0),
        density=2.4,
        friction=0.78,
        restitution=0.06,
        local_boxes=None
    ))]
    #[allow(clippy::too_many_arguments)]
    fn spawn_block(
        &mut self,
        position: (f32, f32, f32),
        half_extents: (f32, f32, f32),
        linvel: (f32, f32, f32),
        angvel: (f32, f32, f32),
        density: f32,
        friction: f32,
        restitution: f32,
        local_boxes: Option<Vec<(f32, f32, f32, f32, f32, f32)>>,
    ) -> u64 {
        let id = self.next_id;
        self.next_id += 1;

        let rb = RigidBodyBuilder::dynamic()
            .translation(vector![position.0, position.1, position.2])
            .linvel(vector![linvel.0, linvel.1, linvel.2])
            .angvel(vector![angvel.0, angvel.1, angvel.2])
            .linear_damping(0.16)
            .angular_damping(0.32)
            .can_sleep(true)
            .build();
        let rb_handle = self.rigid_body_set.insert(rb);

        let collider = match local_boxes {
            Some(boxes) if !boxes.is_empty() => {
                let shapes: Vec<(Isometry<Real>, SharedShape)> = boxes
                    .into_iter()
                    .map(|(lx, ly, lz, hx, hy, hz)| {
                        (
                            Isometry::translation(lx, ly, lz),
                            SharedShape::cuboid(hx.max(0.05), hy.max(0.05), hz.max(0.05)),
                        )
                    })
                    .collect();
                ColliderBuilder::compound(shapes)
                    .density(density.max(0.1))
                    .friction(friction)
                    .restitution(restitution)
                    .build()
            }
            _ => ColliderBuilder::cuboid(
                half_extents.0.max(0.05),
                half_extents.1.max(0.05),
                half_extents.2.max(0.05),
            )
            .density(density.max(0.1))
            .friction(friction)
            .restitution(restitution)
            .build(),
        };

        self.collider_set
            .insert_with_parent(collider, rb_handle, &mut self.rigid_body_set);
        self.dynamic_bodies.insert(id, rb_handle);
        id
    }

    /// Remove a dynamic rigid block (e.g., when sliced further or vaporized).
    fn remove_block(&mut self, block_id: u64) -> bool {
        let Some(handle) = self.dynamic_bodies.remove(&block_id) else {
            return false;
        };
        self.rigid_body_set.remove(
            handle,
            &mut self.island_manager,
            &mut self.collider_set,
            &mut self.impulse_joint_set,
            &mut self.multibody_joint_set,
            true,
        );
        true
    }

    /// Apply a radial blast/slash impulse and wake all dynamic blocks inside `radius`.
    #[pyo3(signature = (center, radius, strength, lift=0.35))]
    fn apply_radial_impulse(
        &mut self,
        center: (f32, f32, f32),
        radius: f32,
        strength: f32,
        lift: f32,
    ) -> usize {
        if radius <= 0.0 || !radius.is_finite() || !strength.is_finite() || !lift.is_finite() {
            return 0;
        }
        let c = vector![center.0, center.1, center.2];
        let r2 = radius * radius;
        let mut affected = 0usize;
        for &handle in self.dynamic_bodies.values() {
            if let Some(rb) = self.rigid_body_set.get_mut(handle) {
                let delta = *rb.translation() - c;
                let dist2 = delta.norm_squared();
                if dist2 <= r2 {
                    let dist = dist2.sqrt().max(0.15);
                    let falloff = (1.0 - dist / radius.max(0.15)).clamp(0.1, 1.0);
                    let dir = delta / dist;
                    let imp = (dir + vector![0.0, lift, 0.0])
                        .try_normalize(1e-6)
                        .unwrap_or_else(Vector::y)
                        * (strength * falloff * rb.mass());
                    rb.wake_up(true);
                    rb.apply_impulse(imp, true);
                    affected += 1;
                }
            }
        }
        affected
    }

    /// Step the rigid-body simulation by `dt` seconds and return `(block_states, crush_contacts)`.
    #[pyo3(signature = (dt, crush_impulse_threshold=18.0, max_crush_contacts=24))]
    fn step(
        &mut self,
        dt: f32,
        crush_impulse_threshold: f32,
        max_crush_contacts: usize,
    ) -> (Vec<BlockStepResult>, Vec<CrushContact>) {
        if !dt.is_finite() || dt <= 0.0 {
            return (Vec::new(), Vec::new());
        }
        self.integration_parameters.dt = dt.min(1.0 / 20.0);
        self.physics_pipeline.step(
            &self.gravity,
            &self.integration_parameters,
            &mut self.island_manager,
            &mut self.broad_phase,
            &mut self.narrow_phase,
            &mut self.rigid_body_set,
            &mut self.collider_set,
            &mut self.impulse_joint_set,
            &mut self.multibody_joint_set,
            &mut self.ccd_solver,
            Some(&mut self.query_pipeline),
            &(),
            &(),
        );

        let mut results = Vec::with_capacity(self.dynamic_bodies.len());
        for (&id, &handle) in &self.dynamic_bodies {
            if let Some(rb) = self.rigid_body_set.get(handle) {
                let t = rb.translation();
                let r = rb.rotation();
                let v = rb.linvel();
                results.push((
                    id,
                    (t.x, t.y, t.z),
                    (r.i, r.j, r.k, r.w),
                    (v.x, v.y, v.z),
                    rb.is_sleeping(),
                ));
            }
        }

        let mut crushes = Vec::new();
        if max_crush_contacts > 0 {
            for pair in self.narrow_phase.contact_pairs() {
                if !pair.has_any_active_contact {
                    continue;
                }
                let col1 = match self.collider_set.get(pair.collider1) {
                    Some(c) => c,
                    None => continue,
                };
                let pos1 = *col1.position();
                for manifold in &pair.manifolds {
                    let mut best_imp = 0.0f32;
                    let mut best_pt: Option<Point<Real>> = None;
                    for pt in &manifold.points {
                        if pt.data.impulse > best_imp {
                            best_imp = pt.data.impulse;
                            best_pt = Some(
                                pos1 * manifold.subshape_pos1.unwrap_or_default() * pt.local_p1,
                            );
                        }
                    }
                    if best_imp >= crush_impulse_threshold {
                        if let Some(wp) = best_pt {
                            crushes.push((wp.x, wp.y, wp.z, best_imp));
                            if crushes.len() >= max_crush_contacts {
                                break;
                            }
                        }
                    }
                }
                if crushes.len() >= max_crush_contacts {
                    break;
                }
            }
        }

        (results, crushes)
    }

    fn dynamic_count(&self) -> usize {
        self.dynamic_bodies.len()
    }

    fn static_count(&self) -> usize {
        self.static_colliders.len()
    }

    fn clear_dynamic(&mut self) {
        let ids: Vec<u64> = self.dynamic_bodies.keys().copied().collect();
        for id in ids {
            self.remove_block(id);
        }
    }

    fn reset(&mut self) {
        self.clear_dynamic();
        let sids: Vec<u64> = self.static_colliders.keys().copied().collect();
        for sid in sids {
            if let Some(h) = self.static_colliders.remove(&sid) {
                self.collider_set.remove(
                    h,
                    &mut self.island_manager,
                    &mut self.rigid_body_set,
                    true,
                );
            }
        }
        let _ = self.ground_handle;
    }
}

#[pyfunction]
fn engine_version() -> &'static str {
    "vector_rust_physics 0.1.0 (rapier3d 0.22)"
}

#[pymodule]
fn vector_rust_physics(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<RustRigidWorld>()?;
    m.add_function(wrap_pyfunction!(engine_version, m)?)?;
    Ok(())
}
