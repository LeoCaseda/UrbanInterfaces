import random
from shapely.geometry import Polygon, LineString


class Shape():
    def __init__(self, segments, properties, type="freehand"):
        self.segments = segments
        self.coords = []
        self.type = type
          # Propiedades
        self.properties = properties
        self.get_coords()
        
    
    

        self.avg = sum(self.properties.values()) / len(self.properties)
        
        
      
    def get_coords(self):
        for segment in self.segments:
            coord1, coord2 = segment["segment"]
            self.coords.append(coord1, coord2)
        self.coords = list(self.coords.exterior.coords)    
        self.coords = [coord for point in self.coords for coord in point]
        
        

    
    
        
    
    
        
    
    

        
