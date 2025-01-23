import random
from shapely.geometry import Polygon, LineString


class Shape():
    def __init__(self, segments, properties, shape_polygon : Polygon, type="freehand"):
        self.segments = segments
        self.coords = list(shape_polygon.exterior.coords)
        self.type = type
        self.polygon = shape_polygon
        # Propiedades
        self.properties = properties
        self.avg = sum(self.properties.values()) / len(self.properties)
        
        
    #Este método se encarga de obtener todas las coordenadas de los segmentos. Luego, elige coordenadas estratégicas para volver a redibujar la shape 
    # y convierte la lista de coordenadas de [[x1, y1],[x2, y2]] a [x1, y1, x2, y2]
    def get_coords(self):
        for segment in self.segments:
            coord1, coord2 = segment["segment"]
            self.coords.append(coord1, coord2)
        self.coords = list(self.coords.exterior.coords)    
        self.coords = [coord for point in self.coords for coord in point]
        
        

    
    
        
    
    
        
    
    

        
