-- detroit-transit-drop-route-stop-cell
-- CREATE VIEW does not replace an existing view. Drop it so the next
-- statement can recreate the projection, including route name columns.
DROP VIEW IF EXISTS `detroit_transit_dim_gtfs_route_stop_cell_typed`;
