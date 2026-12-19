function [unique_keys, out] = groupmean(keys, values)
%GROUPMEAN Mean of values for each unique row of keys (MATLAB groupsummary equivalent).
  [unique_keys, ~, group] = unique(keys, 'rows');
  ncols = size(values, 2);
  out = zeros(size(unique_keys, 1), ncols);
  for col = 1:ncols
    out(:, col) = accumarray(group, values(:, col), [], @mean);
  end
end
