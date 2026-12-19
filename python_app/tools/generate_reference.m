1; % Octave script: generate numerical reference data for the Python tests.
% Run from any directory with:
%   octave --eval "run('python_app/tools/generate_reference.m')"

tools_dir = fileparts(mfilename('fullpath'));
python_app_dir = fileparts(tools_dir);
repo_root = fileparts(python_app_dir);
addpath(fullfile(tools_dir, 'octave_lib'));
ref_dir = fullfile(python_app_dir, 'tests', 'reference');
if ~exist(ref_dir, 'dir')
  mkdir(ref_dir);
end
data_dir = fullfile(repo_root, 'data');

%% ------------------------------------------------------------------
% Elemental functions
%% ------------------------------------------------------------------
x_dowell = (linspace(0, 20, 100))';
psi_dowell = dowell_proximity_function(x_dowell);
write_csv(fullfile(ref_dir, 'dowell_reference.csv'), ...
    [x_dowell, psi_dowell], 'x,psi');

speeds_s = [0; 250; 1000; 2500; 5000];
scaling_rows = [];
for temp = [20, 80]
  for hf = [false, true]
    scaling = ac_loss_scaling_factor(speeds_s, temp, 4, hf);
    scaling_rows = [scaling_rows; ...
        [speeds_s, temp * ones(size(speeds_s)), hf * ones(size(speeds_s)), scaling]];
  end
end
write_csv(fullfile(ref_dir, 'ac_scaling_reference.csv'), scaling_rows, ...
    'speed_rpm,temperature_c,use_hf_dowell,scaling_factor');

is_vals = [-500; -125; 0; 125; 500];
phase_vals = [-90; -30; 0; 45; 90];
phase_rad = deg2rad(phase_vals);
id_vals = -is_vals .* sin(phase_rad);
iq_vals = is_vals .* cos(phase_rad);
coordinate_tol = 32 * eps(max(abs(is_vals), 1));
id_vals(abs(id_vals) <= coordinate_tol) = 0;
iq_vals(abs(iq_vals) <= coordinate_tol) = 0;
write_csv(fullfile(ref_dir, 'polar_reference.csv'), ...
    [is_vals, phase_vals, id_vals, iq_vals], 'Is,PhaseAdvance_deg,Id,Iq');

%% Efficiency reference (motor and generator)
speeds_e = [0; 1000; 1000; 1000; 1000; -100; 1000; 1000];
torques_e = [0; 50; -50; 0; 10; -50; 1e-8; 100];
losses_e = [10; 100; 100; 100; 100; 100; 100; -1];
efficiency_rows = [];
for include_generator = [false, true]
  mechanical_power = torques_e .* (2 * pi * speeds_e / 60);
  generator_input_power = -mechanical_power;
  torque_zero_tolerance = 10 * 1e-6;
  valid_rows = isfinite(mechanical_power) & isfinite(speeds_e) & ...
      isfinite(torques_e) & isfinite(losses_e) & (speeds_e >= 0) & ...
      ((speeds_e == 0) | (abs(torques_e) <= torque_zero_tolerance) | ...
      ((mechanical_power > 0) & (torques_e > torque_zero_tolerance)) | ...
      (include_generator & (mechanical_power < 0) & ...
      (torques_e < -torque_zero_tolerance) & ...
      (generator_input_power > losses_e))) & (losses_e >= 0);
  efficiency = nan(size(speeds_e));
  efficiency(valid_rows) = 0;
  positive_rows = valid_rows & (mechanical_power > 0) & ...
      (torques_e > torque_zero_tolerance);
  generator_rows = valid_rows & (mechanical_power < 0) & ...
      (torques_e < -torque_zero_tolerance);
  efficiency(positive_rows) = mechanical_power(positive_rows) ./ ...
      (mechanical_power(positive_rows) + losses_e(positive_rows));
  efficiency(generator_rows) = ...
      (generator_input_power(generator_rows) - losses_e(generator_rows)) ./ ...
      generator_input_power(generator_rows);
  efficiency_rows = [efficiency_rows; ...
      [speeds_e, torques_e, losses_e, include_generator * ones(size(speeds_e)), efficiency]];
end
write_csv(fullfile(ref_dir, 'efficiency_reference.csv'), efficiency_rows, ...
    'speed_rpm,torque,total_loss,include_generator,efficiency');

%% ------------------------------------------------------------------
% Load and aggregate the raw map CSV files (independent Octave implementation)
%% ------------------------------------------------------------------
torque_raw = dlmread(fullfile(data_dir, 'maxwell', 'TorqueMap.csv'), ',', 1, 0);
flux_raw = dlmread(fullfile(data_dir, 'maxwell', 'FluxMap.csv'), ',', 1, 0);
core_raw = dlmread(fullfile(data_dir, 'maxwell', 'CoreLossMap.csv'), ',', 1, 0);

[torque_keys, torque_values] = groupmean(torque_raw(:, [3, 1, 2]), torque_raw(:, 4));
[flux_keys, flux_values] = groupmean(flux_raw(:, [2, 1, 3]), flux_raw(:, [5, 6]));

[shared_keys, ia, ib] = intersect(torque_keys, flux_keys, 'rows');
map_keys = shared_keys;
map_torque = torque_values(ia, :);
map_flux = flux_values(ib, :);

core_filtered = core_raw(core_raw(:, 4) >= 5 & core_raw(:, 4) <= 6, :);
[core_keys, core_values] = groupmean(core_filtered(:, [2, 1, 3]), ...
    core_filtered(:, [5, 6, 7]));
[map_keys2, ia2, ib2] = intersect(map_keys, core_keys, 'rows');
map_keys = map_keys2;
map_values = [map_torque(ia2, :), map_flux(ib2, :), core_values(ib2, :)];
% map_values columns: AvgTorque, PsiD, PsiQ, EddyCurrentLoss, ExcessLoss, HysteresisLoss

valid_rows = all(isfinite(map_keys), 2) & all(isfinite(map_values), 2);
map_keys = map_keys(valid_rows, :);
map_values = map_values(valid_rows, :);

%% Build the complete Cartesian grid (MATLAB sub2ind/reshape equivalent)
if_axis = unique(map_keys(:, 1));
id_axis = unique(map_keys(:, 2));
iq_axis = unique(map_keys(:, 3));
[~, if_idx] = ismember(map_keys(:, 1), if_axis);
[~, id_idx] = ismember(map_keys(:, 2), id_axis);
[~, iq_idx] = ismember(map_keys(:, 3), iq_axis);
grid_size = [numel(if_axis), numel(id_axis), numel(iq_axis)];
linear = sub2ind(grid_size, if_idx, id_idx, iq_idx);
is_complete = numel(linear) == prod(grid_size) && ...
    isequal(sort(linear), (1:prod(grid_size))');
assert(is_complete, 'Expected a complete map grid');
[~, order] = sort(linear);
n_values = size(map_values, 2);
grid_values = zeros(grid_size(1), grid_size(2), grid_size(3), n_values);
for col = 1:n_values
  grid_values(:, :, :, col) = reshape(map_values(order, col), grid_size);
end
map_axes = {if_axis, id_axis, iq_axis};

%% Query points: map nodes, random interior points and outside-grid points
rng(42);
n_nodes = 100;
n_random = 100;
n_outside = 20;
node_indices = randi(size(map_keys, 1), n_nodes, 1);
random_if = if_axis(1) + rand(n_random, 1) * (if_axis(end) - if_axis(1));
random_id = id_axis(1) + rand(n_random, 1) * (id_axis(end) - id_axis(1));
random_iq = iq_axis(1) + rand(n_random, 1) * (iq_axis(end) - iq_axis(1));
outside_if = if_axis(end) + 1 + rand(n_outside, 1) * 10;
outside_id = id_axis(1) + rand(n_outside, 1) * (id_axis(end) - id_axis(1));
outside_iq = iq_axis(1) + rand(n_outside, 1) * (iq_axis(end) - iq_axis(1));
query = [map_keys(node_indices, :); ...
    [random_if, random_id, random_iq]; ...
    [outside_if, outside_id, outside_iq]];

ref_values = zeros(size(query, 1), n_values);
for col = 1:n_values
  ref_values(:, col) = trilinear_interp(map_axes, grid_values(:, :, :, col), query);
end
write_csv(fullfile(ref_dir, 'interpolation_reference.csv'), [query, ref_values], ...
    'If,Id,Iq,Torque,PsiD,PsiQ,EddyCurrentLoss,ExcessLoss,HysteresisLoss');

%% Constraint and loss reference (AC loss scale set to zero)
n_pts = 60;
if_vals = if_axis(1) + rand(n_pts, 1) * (min(if_axis(end), 6.4) - if_axis(1));
id_vals = id_axis(1) + rand(n_pts, 1) * (id_axis(end) - id_axis(1));
iq_vals = iq_axis(1) + rand(n_pts, 1) * (iq_axis(end) - iq_axis(1));
speed_choices = [0; 250; 1000; 2500; 5000];
speed_pts = speed_choices(randi(numel(speed_choices), n_pts, 1));
torque_requests = rand(n_pts, 1) * max(map_values(:, 1));

Rs_operating = 40.9e-3;
Rf_operating = 11.48;
voltage_limit = 750 / sqrt(3);
i_peak_limit = 190;
pole_pairs = 4;
n_ref = 2500;

constraint_rows = zeros(n_pts, 8);
loss_rows = zeros(n_pts, 5);
for k = 1:n_pts
  point = [if_vals(k), id_vals(k), iq_vals(k)];
  torque = trilinear_interp(map_axes, grid_values(:, :, :, 1), point);
  psi_d = trilinear_interp(map_axes, grid_values(:, :, :, 2), point);
  psi_q = trilinear_interp(map_axes, grid_values(:, :, :, 3), point);
  c_ref = [1, 1];
  ceq_ref = 1;
  if all(isfinite([torque, psi_d, psi_q]))
    omega_electrical = pole_pairs * (2 * pi * speed_pts(k) / 60);
    vd = Rs_operating * point(2) - omega_electrical * psi_q;
    vq = Rs_operating * point(3) + omega_electrical * psi_d;
    voltage_peak_value = hypot(vd, vq);
    i_peak_value = hypot(point(2), point(3));
    c_ref = [voltage_peak_value - voltage_limit, i_peak_value - i_peak_limit];
    ceq_ref = torque - torque_requests(k);
  end
  constraint_rows(k, :) = [point, speed_pts(k), torque_requests(k), ...
      c_ref(1), c_ref(2), ceq_ref];

  speed_ratio = speed_pts(k) / n_ref;
  eddy = trilinear_interp(map_axes, grid_values(:, :, :, 4), point);
  excess = trilinear_interp(map_axes, grid_values(:, :, :, 5), point);
  hyst = trilinear_interp(map_axes, grid_values(:, :, :, 6), point);
  loss_value = 1.5 * Rs_operating * (point(2)^2 + point(3)^2) + ...
      Rf_operating * point(1)^2 + hyst * speed_ratio + ...
      excess * speed_ratio^1.5 + eddy * speed_ratio^2;
  loss_rows(k, :) = [point, speed_pts(k), loss_value];
end
write_csv(fullfile(ref_dir, 'constraint_reference.csv'), constraint_rows, ...
    'If,Id,Iq,speed_rpm,torque_request,c_voltage,c_current,ceq_torque');
write_csv(fullfile(ref_dir, 'loss_reference.csv'), loss_rows, ...
    'If,Id,Iq,speed_rpm,total_loss_no_ac');

%% AC loss reference (linear inside hull, nearest outside)
ac_raw = dlmread(fullfile(data_dir, 'motor-cad', 'ACLossMap.csv'), ',', 1, 0);
ac_keys = ac_raw(:, [1, 2, 3]);
ac_values = ac_raw(:, 4);
valid_ac = all(isfinite(ac_keys), 2) & isfinite(ac_values);
[ac_keys_u, ac_values_u] = groupmean(ac_keys(valid_ac, :), ac_values(valid_ac));
try
  ac_linear = griddata(ac_keys_u(:, 1), ac_keys_u(:, 2), ac_keys_u(:, 3), ...
      ac_values_u, query(:, 1), query(:, 2), query(:, 3), 'linear');
  ac_nearest = griddata(ac_keys_u(:, 1), ac_keys_u(:, 2), ac_keys_u(:, 3), ...
      ac_values_u, query(:, 1), query(:, 2), query(:, 3), 'nearest');
  outside_ac = isnan(ac_linear);
  ac_linear(outside_ac) = ac_nearest(outside_ac);
  write_csv(fullfile(ref_dir, 'ac_loss_reference.csv'), [query, ac_linear], ...
      'If,Id,Iq,ACTotalLosses');
catch err
  disp(['AC loss reference skipped: ' err.message]);
end

disp('Reference data generated in tests/reference');
