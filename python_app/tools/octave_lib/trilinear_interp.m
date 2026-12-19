function v = trilinear_interp(axes, values, query)
%TRILINEAR_INTERP Linear interpolation on a complete Cartesian grid.
%   axes is a 1x3 cell array of sorted coordinate vectors; values has size
%   [numel(axes{1}), numel(axes{2}), numel(axes{3})]; query is Nx3.
%   Returns NaN outside the grid, like MATLAB griddedInterpolant 'none'.
  n = size(query, 1);
  v = nan(n, 1);
  for k = 1:n
    p = query(k, :);
    idx = zeros(1, 3);
    t = zeros(1, 3);
    outside = false;
    for d = 1:3
      axis = axes{d};
      if p(d) < axis(1) || p(d) > axis(end)
        outside = true;
        break
      end
      j = find(axis <= p(d), 1, 'last');
      if j >= numel(axis)
        j = numel(axis) - 1;
        t(d) = 1;
      else
        t(d) = (p(d) - axis(j)) / (axis(j + 1) - axis(j));
      end
      idx(d) = j;
    end
    if outside
      continue
    end
    value = 0;
    for di = 0:1
      for dj = 0:1
        for dk = 0:1
          wx = (di == 0) * (1 - t(1)) + (di == 1) * t(1);
          wy = (dj == 0) * (1 - t(2)) + (dj == 1) * t(2);
          wz = (dk == 0) * (1 - t(3)) + (dk == 1) * t(3);
          w = wx * wy * wz;
          value = value + w * values(idx(1) + di, idx(2) + dj, idx(3) + dk);
        end
      end
    end
    v(k) = value;
  end
end
