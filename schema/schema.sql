-- A small made-up shop. Every pattern in this repository runs against these three tables.

CREATE TABLE dbo.OrderStatus (
    StatusCode varchar(20)  NOT NULL CONSTRAINT PK_OrderStatus PRIMARY KEY,
    Label      nvarchar(50) NOT NULL,
    SortOrder  int          NOT NULL
);

CREATE TABLE dbo.Customer (
    CustomerId int IDENTITY(1, 1) NOT NULL CONSTRAINT PK_Customer PRIMARY KEY,
    Email      nvarchar(200) NOT NULL,
    FullName   nvarchar(100) NOT NULL,
    -- The customer who referred this one, if any.
    ReferredBy int NULL CONSTRAINT FK_Customer_ReferredBy REFERENCES dbo.Customer (CustomerId)
);

CREATE TABLE dbo.CustomerOrder (
    OrderId    int IDENTITY(1, 1) NOT NULL CONSTRAINT PK_CustomerOrder PRIMARY KEY,
    -- NULL for an order placed without an account (a guest checkout).
    CustomerId int NULL CONSTRAINT FK_CustomerOrder_Customer REFERENCES dbo.Customer (CustomerId),
    StatusCode varchar(20) NOT NULL CONSTRAINT FK_CustomerOrder_Status REFERENCES dbo.OrderStatus (StatusCode),
    Total      decimal(10, 2) NOT NULL,
    PlacedAt   datetime2(0)   NOT NULL
);
