%% Vincolo di coppia
function [c,ceq] = TorqueConstraint(x,Treq,F_T)

c = [];

ceq = F_T(x(1),x(2),x(3)) - Treq;

end