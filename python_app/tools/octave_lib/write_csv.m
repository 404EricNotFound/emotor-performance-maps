function write_csv(filename, data, header)
%WRITE_CSV Write numeric matrix with full double precision.
  fid = fopen(filename, 'w');
  if fid < 0
    error('Cannot open %s for writing', filename);
  end
  if nargin >= 3 && ~isempty(header)
    fprintf(fid, '%s\n', header);
  end
  for row = 1:size(data, 1)
    for col = 1:size(data, 2)
      if col > 1
        fprintf(fid, ',');
      end
      fprintf(fid, '%.17g', data(row, col));
    end
    fprintf(fid, '\n');
  end
  fclose(fid);
end
