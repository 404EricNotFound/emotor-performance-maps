function scaling = ac_loss_scaling_factor(speed_rpm, winding_temperature_c, pole_pairs, use_hf_dowell)
%AC_LOSS_SCALING_FACTOR Copy of MATLAB calculateACLossScalingFactor defaults.
  AC_LOSS_REFERENCE_SPEED_RPM = 2500;
  COPPER_REFERENCE_TEMPERATURE_C = 20;
  COPPER_TEMPERATURE_COEFFICIENT = 0.00393;
  COPPER_RESISTIVITY_REFERENCE = 1.724e-8;
  COPPER_BUNDLE_HEIGHT = 2.38212126696912e-3;

  temperature_factor = 1 + COPPER_TEMPERATURE_COEFFICIENT * ...
      (winding_temperature_c - COPPER_REFERENCE_TEMPERATURE_C);
  if ~use_hf_dowell
    scaling = (speed_rpm ./ AC_LOSS_REFERENCE_SPEED_RPM) .^ 2 ./ temperature_factor;
    return
  end

  frequency = (speed_rpm ./ 60) .* pole_pairs;
  reference_frequency = (AC_LOSS_REFERENCE_SPEED_RPM / 60) * pole_pairs;
  resistivity = COPPER_RESISTIVITY_REFERENCE * temperature_factor;
  skin_depth = sqrt(resistivity ./ (pi * 4e-7 * pi .* frequency));
  reference_skin_depth = sqrt(COPPER_RESISTIVITY_REFERENCE / ...
      (pi * 4e-7 * pi * reference_frequency));
  xi = COPPER_BUNDLE_HEIGHT ./ skin_depth;
  reference_xi = COPPER_BUNDLE_HEIGHT / reference_skin_depth;
  reference_psi = dowell_proximity_function(reference_xi);

  scaling = zeros(size(speed_rpm));
  nonzero_speed = speed_rpm ~= 0;
  scaling(nonzero_speed) = dowell_proximity_function(xi(nonzero_speed)) ./ reference_psi;
end
