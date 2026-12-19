function psi = dowell_proximity_function(x)
%DOWELL_PROXIMITY_FUNCTION MATLAB-equivalent Dowell proximity function.
  psi = x .* (sinh(x) - sin(x)) ./ (cosh(x) + cos(x));
end
